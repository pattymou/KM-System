"""Stage 4B (reservation availability) & Stage 4C (verification case progress) contract, ACL, routing, and formatting tests."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import os
import unittest
from unittest.mock import Mock, patch
import httpx

from src.csit_access import AuthorityClient
from src.knowledge_access import AccessContext, AccessDenied, knowledge_scope
from src.km_permissions import Permissions
from src.keeper import routing
from src.zone_pages.agent import ZoneAgent
from src.zone_pages.planning import query_plan
from src.zone_pages.time_context import time_context
from src.zone_pages.tools import ToolExecutor
from src.zone_pages.stage4_live import (
    reservation_lookup,
    case_progress_lookup,
    format_equipment_availability,
    format_case_progress,
)
from src.web_api.openai_compatible_client import RagBudget
from tests.knowledge_access.test_authority import Auth, Fence, subject

NOW_FIXED = datetime(2026, 12, 30, 6, 0, tzinfo=timezone.utc)  # 2026-12-30 14:00 Asia/Taipei


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _eq_avail_dto(**overrides) -> dict:
    base = {
        'equipmentId': 'DEV-KM-FSW-20261209',
        'equipmentName': 'FSW',
        'model': 'FSW-1',
        'equipmentCount': 1,
        'authoritativeStatus': '可借用',
        'isMasterStatusBookable': True,
        'isFixedInEnvironment': False,
        'fixedEnvironmentId': None,
        'fixedEnvironmentName': None,
        'custodian': 'Team Lead DEV',
        'isInUse': False,
        'usageStatus': 'Idle',
        'currentBorrower': None,
        'hasOverdueUnreturned': False,
        'fromUtc': '2026-12-31T00:00:00+00:00',
        'toUtc': '2027-01-01T00:00:00+00:00',
        'availabilityStatus': 'Available',
        'confirmationStatus': 'Confirmed',
        'isReservable': True,
        'isWindowFullyAvailable': True,
        'blockingReasons': [],
        'blockingReservations': [],
        'totalBlockingReservationCount': 0,
        'blockingReservationsTruncated': False,
        'availableSlots': [
            {'startUtc': '2026-12-31T00:00:00+00:00', 'endUtc': '2027-01-01T00:00:00+00:00', 'durationMinutes': 1440},
        ],
        'totalAvailableSlotCount': 1,
        'availableSlotsTruncated': False,
        'checkedAtUtc': _now_iso(),
    }
    base.update(overrides)
    return base


def _env_avail_dto(env_id='11111111-1111-1111-1111-111111111111', **overrides) -> dict:
    base = {
        'environmentId': env_id,
        'environmentCode': 'RF-CHAMBER-A',
        'environmentName': '5G RF Chamber A',
        'site': '8F',
        'environmentStatus': 'Active',
        'readinessStatus': 'NotReady',
        'equipmentCount': 2,
        'presentEquipmentCount': 1,
        'inUseEquipmentCount': 1,
        'hasOverdueUnreturned': False,
        'fromUtc': '2026-12-31T00:00:00+00:00',
        'toUtc': '2027-01-01T00:00:00+00:00',
        'availabilityStatus': 'NotReady',
        'confirmationStatus': 'Confirmed',
        'isReservable': False,
        'isWindowFullyAvailable': False,
        'blockingReasons': ['readiness:DeviceOutOfEnvironment'],
        'readinessIssues': [{
            'issueType': 'DeviceOutOfEnvironment',
            'equipmentId': 'DEV-KM-VNA-20261209',
            'equipmentName': 'VNA',
            'authoritativeStatus': '異常維修中',
            'message': 'VNA 目前不在環境內且異常維修中',
        }],
        'blockingReservations': [],
        'totalBlockingReservationCount': 0,
        'blockingReservationsTruncated': False,
        'availableSlots': [],
        'totalAvailableSlotCount': 0,
        'availableSlotsTruncated': False,
        'memberEquipment': [{
            'equipmentId': 'DEV-KM-VNA-20261209',
            'equipmentName': 'VNA',
            'model': 'VNA-1',
            'authoritativeStatus': '異常維修中',
            'isMasterStatusBookable': False,
            'isInEnvironment': False,
            'custodian': 'Development Admin',
            'isInUse': False,
            'usageStatus': 'Idle',
            'currentBorrower': None,
            'hasOverdueUnreturned': False,
        }],
        'totalMemberEquipmentCount': 2,
        'memberEquipmentTruncated': True,
        'checkedAtUtc': _now_iso(),
    }
    base.update(overrides)
    return base


def _case_progress_dto(**overrides) -> dict:
    base = {
        'applicationNo': 'VA-20261229-000034',
        'productModel': 'CAM2301-RoHS-QGZ',
        'projectName': 'CAM2301-RoHS-QGZ',
        'department': 'DEV Test',
        'applicationStatus': 'Accepted',
        'submittedAtUtc': '2026-12-29T07:06:36+00:00',
        'acceptedAtUtc': '2026-12-29T07:06:36+00:00',
        'returnedAtUtc': None,
        'rejectedAtUtc': None,
        'updatedAtUtc': '2026-12-29T07:06:36+00:00',
        'hasExecutionCase': True,
        'caseStatus': 'Open',
        'totalTasks': 1,
        'completedTasks': 0,
        'progressPercent': 0,
        'expectedEndDate': '2027-01-05',
        'tasks': [{
            'taskId': 'dd0b8a0f-5dfc-4fa7-aaff-b0c309b2f13c',
            'taskNo': 'VA-20261229-000034-CELLULAR_OTA_THROUGHPUT',
            'name': 'LTE/5G OTA Throughput Test',
            'category': 'Cellular UE',
            'status': 'Open',
            'actualCompletionDate': None,
        }],
        'totalTaskCount': 1,
        'tasksTruncated': False,
        'checkedAtUtc': _now_iso(),
    }
    base.update(overrides)
    return base


class Stage4LiveBusinessTests(unittest.TestCase):
    def setUp(self):
        self.staff = replace(subject(), roles=frozenset({'CsitStaff'}), km_role='Admin')
        self.rd_admin = replace(subject(), roles=frozenset({'RdApplicant'}), km_role='Admin')
        self.rd_user = replace(subject(), roles=frozenset({'RdApplicant'}), km_role='User')

    def _mock_client(self, responder, who=None, revoke_after_first=False):
        who = who or self.staff
        calls = {'n': 0}
        authority = dict(
            subject=who.subject, account=who.account, department=who.department,
            identityCategory='CsitStaff' if 'CsitStaff' in who.roles else 'RdApplicant',
            isActive=True, csitAccessActive=True, securityVersion=who.security_version,
            kmAccessStatus='Active', kmRole=who.km_role,
            kmAuthorizationVersion=who.km_authorization_version,
            csitAuthorizationVersion=who.authorization_version,
            checkedAtUtc=_now_iso(),
        )

        def handler(request):
            if request.url.path.endswith('/km-access-status'):
                val = {**authority, 'checkedAtUtc': _now_iso()}
                if revoke_after_first and calls['n'] >= 1:
                    val['kmAccessStatus'] = 'Disabled'
                return httpx.Response(200, json=val, headers={'Cache-Control': 'no-store'})
            calls['n'] += 1
            return responder(request)

        client = AuthorityClient('https://csit.example.test', Auth(), Fence(), httpx.MockTransport(handler))
        self.addCleanup(client.close)
        return client, calls

    # ---- 1. Feature flags OFF by default ----

    def test_feature_flags_default_off_keep_capabilities_unavailable(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('KM_STAGE4_RESERVATION_LIVE', None)
            os.environ.pop('KM_STAGE4_CASE_PROGRESS_LIVE', None)
            p4b = query_plan('DEV-KM-FSW-20261209 明天有沒有空檔？', now=NOW_FIXED)
            p4c = query_plan('VA-20261229-000034 目前驗證進度？', now=NOW_FIXED)
            self.assertEqual(p4b['operation'], 'reservation_availability')
            self.assertEqual(p4b['capability_status'], 'unavailable')
            self.assertEqual(p4b['tools'], [])
            self.assertEqual(p4c['operation'], 'case_progress')
            self.assertEqual(p4c['capability_status'], 'unavailable')
            self.assertEqual(p4c['tools'], [])

    # ---- 2. Asia/Taipei natural-language time parsing ----

    def test_taipei_time_parsing_natural_dates_and_clock_ranges(self):
        # Cross-year M月D日 (Dec 30 -> Jan 2 next year) + afternoon clock range
        t1 = time_context('1月2日 下午1點到5點 FSW 可以預約嗎', now=NOW_FIXED)
        self.assertEqual(t1['date_start'], '2027-01-02')
        self.assertEqual(t1['query_start_utc'], '2027-01-02T05:00:00+00:00')
        self.assertEqual(t1['query_end_utc'], '2027-01-02T09:00:00+00:00')
        self.assertTrue(t1['period_resolved'])

        # Explicit ISO range 2026/12/31 09:00-17:00
        t2 = time_context('DEV-KM-FSW-20261209 2026/12/31 09:00-17:00 有空檔嗎', now=NOW_FIXED)
        self.assertEqual(t2['query_start_utc'], '2026-12-31T01:00:00+00:00')
        self.assertEqual(t2['query_end_utc'], '2026-12-31T09:00:00+00:00')

        # Multi-day date range
        t3 = time_context('2026-12-31 到 2027-01-02 FSW 預約空檔', now=NOW_FIXED)
        self.assertEqual(t3['date_start'], '2026-12-31')
        self.assertEqual(t3['date_end_exclusive'], '2027-01-03')

        # Next week specific weekday: Dec 30, 2026 is Wednesday -> next week Monday is 2027-01-04
        t4 = time_context('下週一 VNA 可以借嗎', now=NOW_FIXED)
        self.assertEqual(t4['date_start'], '2027-01-04')

        # Period without KM_BUSINESS_PERIODS_JSON stays unresolved (backward compat)
        t5 = time_context('明天下午 FSW 有空嗎', now=NOW_FIXED, periods={})
        self.assertFalse(t5['period_resolved'])
        self.assertIsNone(t5['query_start_utc'])

    # ---- 3. Stage 4B AuthorityClient contract, ACL, Fail-Closed & truncation ----

    def test_4b_equipment_availability_all_states_and_strict_validation(self):
        # Available
        dto_ok = _eq_avail_dto()
        client, _ = self._mock_client(lambda r: httpx.Response(200, json=dto_ok, headers={'Cache-Control': 'no-store'}))
        out = client.equipment_reservation_availability(self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')
        self.assertEqual(out['availabilityStatus'], 'Available')

        # UnableToConfirm (overdue unreturned)
        dto_overdue = _eq_avail_dto(
            equipmentId='DEV-KM-CMW500-20261209', equipmentName='CMW500', model='CMW500',
            custodian='Development Admin', isInUse=True, usageStatus='InUse', hasOverdueUnreturned=True,
            currentBorrower={
                'borrowerName': 'Staff DEV', 'borrowerDepartment': 'DEV', 'reservationNo': 'RSV-20261209-000019',
                'borrowedAtUtc': '2026-12-09T06:17:08+00:00', 'plannedEndUtc': '2026-12-10T04:00:00+00:00', 'isOverdue': True,
            },
            availabilityStatus='UnableToConfirm', confirmationStatus='UnableToConfirm',
            isReservable=None, isWindowFullyAvailable=None,
            blockingReasons=['overdue_unreturned_device_unknown_return_time'],
            blockingReservations=[{
                'reservationNo': 'RSV-20261209-000019', 'reservationStatus': 'Borrowed', 'reservationMode': 'Direct',
                'startUtc': '2026-12-09T06:17:08+00:00', 'endUtc': '2026-12-10T04:00:00+00:00', 'isOverdue': True,
                'conflictingEquipment': [{'equipmentId': 'DEV-KM-CMW500-20261209', 'equipmentName': 'CMW500', 'model': 'CMW500'}],
            }],
            totalBlockingReservationCount=1, blockingReservationsTruncated=False,
            availableSlots=[], totalAvailableSlotCount=0, availableSlotsTruncated=False,
        )
        client2, _ = self._mock_client(lambda r: httpx.Response(200, json=dto_overdue, headers={'Cache-Control': 'no-store'}))
        out2 = client2.equipment_reservation_availability(self.staff, 'DEV-KM-CMW500-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')
        txt = format_equipment_availability(out2)
        self.assertIn('無法確認是否可預約', txt)
        self.assertIn('Development Admin', txt)
        self.assertIn('Staff DEV', txt)
        self.assertIn('逾期未歸還', txt)
        self.assertNotIn('可預約（查詢時段全段空檔）', txt)

        # NotBookable (異常維修中) & FixedInEnvironment & PartiallyAvailable with truncation
        for status_name, extra, needle in [
            ('NotBookable', dict(authoritativeStatus='異常維修中', isMasterStatusBookable=False, availabilityStatus='NotBookable', isReservable=False, isWindowFullyAvailable=False, availableSlots=[], totalAvailableSlotCount=0, blockingReasons=['master_status_not_bookable:異常維修中']), '異常維修中'),
            ('FixedInEnvironment', dict(isFixedInEnvironment=True, fixedEnvironmentId='11111111-1111-1111-1111-111111111111', fixedEnvironmentName='RF Lab 1', availabilityStatus='FixedInEnvironment', isReservable=False, isWindowFullyAvailable=False, availableSlots=[], totalAvailableSlotCount=0, blockingReasons=['fixed_in_environment_direct_reservation_forbidden']), '固定於測試環境：RF Lab 1'),
            ('PartiallyAvailable', dict(availabilityStatus='PartiallyAvailable', isReservable=True, isWindowFullyAvailable=False, totalAvailableSlotCount=150, availableSlotsTruncated=True), '清單已截斷'),
        ]:
            dto = _eq_avail_dto(**extra)
            c, _ = self._mock_client(lambda r, d=dto: httpx.Response(200, json=d, headers={'Cache-Control': 'no-store'}))
            got = c.equipment_reservation_availability(self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')
            self.assertIn(needle, format_equipment_availability(got), status_name)

        # Fail-Closed on inconsistent UnableToConfirm (claims isReservable=True!)
        bad_dto = _eq_avail_dto(availabilityStatus='UnableToConfirm', confirmationStatus='UnableToConfirm', isReservable=True)
        c_bad, _ = self._mock_client(lambda r: httpx.Response(200, json=bad_dto, headers={'Cache-Control': 'no-store'}))
        with self.assertRaisesRegex(AccessDenied, 'KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'):
            c_bad.equipment_reservation_availability(self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')

        # Window > 31 days rejected locally
        with self.assertRaisesRegex(AccessDenied, 'KM_LIVE_QUERY_INVALID'):
            client.equipment_reservation_availability(self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-02-05T00:00:00Z')

        # Missing no-store rejected Fail-Closed
        c_nocache, _ = self._mock_client(lambda r: httpx.Response(200, json=dto_ok))
        with self.assertRaisesRegex(AccessDenied, 'KM_SOURCE_AUTHORITY_UNAVAILABLE'):
            c_nocache.equipment_reservation_availability(self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')

        # Error status codes: 400, 403, 404 equipment_not_found, 503
        for code, body, expected in [
            (400, {'error': 'invalid_request'}, 'KM_LIVE_QUERY_INVALID'),
            (403, {'error': 'km_access_denied'}, 'KM_EQUIPMENT_ACCESS_DENIED'),
            (404, {'error': 'equipment_not_found'}, 'KM_EQUIPMENT_NOT_FOUND'),
            (503, {'error': 'authority_unavailable', 'status': 'unable_to_confirm'}, 'KM_SOURCE_AUTHORITY_UNAVAILABLE'),
        ]:
            c_err, _ = self._mock_client(lambda r, cd=code, bd=body: httpx.Response(cd, json=bd, headers={'Cache-Control': 'no-store'}))
            with self.assertRaisesRegex(AccessDenied, expected):
                c_err.equipment_reservation_availability(self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')

    def test_4b_rd_applicant_denied_even_with_admin_role_and_revocation_enforced(self):
        # RdApplicant (even km_role=Admin) MUST NOT hit CSIT reservation endpoints at all
        client_rd, calls = self._mock_client(lambda r: httpx.Response(200, json=_eq_avail_dto(), headers={'Cache-Control': 'no-store'}), who=self.rd_admin)
        with self.assertRaisesRegex(AccessDenied, 'KM_EQUIPMENT_ACCESS_DENIED'):
            client_rd.equipment_reservation_availability(self.rd_admin, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')
        with self.assertRaisesRegex(AccessDenied, 'KM_EQUIPMENT_ACCESS_DENIED'):
            client_rd.environment_search(self.rd_admin)
        self.assertEqual(calls['n'], 0)

        # Mid-call revocation triggers KM_SUBJECT_REVOKED
        c_rev, _ = self._mock_client(lambda r: httpx.Response(200, json=_eq_avail_dto(), headers={'Cache-Control': 'no-store'}), revoke_after_first=True)
        with self.assertRaisesRegex(AccessDenied, 'KM_SUBJECT_REVOKED'):
            c_rev.equipment_reservation_availability(self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')

    def test_4b_environment_empty_and_not_ready_and_truncated_members(self):
        c_empty, _ = self._mock_client(lambda r: httpx.Response(200, json={'items': [], 'page': 1, 'pageSize': 20, 'hasMore': False, 'checkedAtUtc': _now_iso()}, headers={'Cache-Control': 'no-store'}))
        res = c_empty.environment_search(self.staff)
        self.assertEqual(res['items'], [])

        env_id = '11111111-1111-1111-1111-111111111111'
        c_env, _ = self._mock_client(lambda r: httpx.Response(200, json=_env_avail_dto(env_id), headers={'Cache-Control': 'no-store'}))
        got = c_env.environment_reservation_availability(self.staff, env_id, '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z')
        self.assertEqual(got['availabilityStatus'], 'NotReady')
        self.assertTrue(got['memberEquipmentTruncated'])

    # ---- 4. Stage 4C AuthorityClient contract, null progress guard, truncation & 404 ----

    def test_4c_case_progress_distinguishes_null_zero_unaccepted_truncated_and_404(self):
        # 1. Accepted with 0 tasks -> progressPercent=None MUST NOT render as 0%
        dto_zero_tasks = _case_progress_dto(
            applicationNo='VA-DEMO-20261125-12', productModel='5G CPE', projectName='韌體驗證',
            totalTasks=0, completedTasks=0, progressPercent=None, tasks=[], totalTaskCount=0, tasksTruncated=False,
        )
        c1, _ = self._mock_client(lambda r: httpx.Response(200, json=dto_zero_tasks, headers={'Cache-Control': 'no-store'}))
        g1 = c1.verification_application_progress(self.staff, 'VA-DEMO-20261125-12')
        txt1 = format_case_progress(g1)
        self.assertIn('目前尚無任務', txt1)
        self.assertIn('非 0%', txt1)
        self.assertNotIn('**0%**', txt1)

        # 2. Submitted (unaccepted, hasExecutionCase=False) -> progressPercent=None
        dto_sub = _case_progress_dto(
            applicationNo='VA-20261103-000030', applicationStatus='Submitted', acceptedAtUtc=None,
            hasExecutionCase=False, caseStatus=None, totalTasks=None, completedTasks=None, progressPercent=None,
            expectedEndDate=None, tasks=[], totalTaskCount=0, tasksTruncated=False,
        )
        c2, _ = self._mock_client(lambda r: httpx.Response(200, json=dto_sub, headers={'Cache-Control': 'no-store'}))
        txt2 = format_case_progress(c2.verification_application_progress(self.staff, 'VA-20261103-000030'))
        self.assertIn('尚未建立執行案件', txt2)
        self.assertIn('非 0%', txt2)
        self.assertNotIn('**0%**', txt2)

        # 3. Truncated tasks -> explicit notice
        dto_trunc = _case_progress_dto(totalTasks=120, completedTasks=60, progressPercent=50, totalTaskCount=120, tasksTruncated=True)
        c3, _ = self._mock_client(lambda r: httpx.Response(200, json=dto_trunc, headers={'Cache-Control': 'no-store'}))
        txt3 = format_case_progress(c3.verification_application_progress(self.staff, 'VA-20261229-000034'))
        self.assertIn('任務明細已截斷', txt3)
        self.assertIn('50%', txt3)

        # 4. Other user's draft / nonexistent -> 404 application_not_found -> KM_APPLICATION_NOT_FOUND
        c404, _ = self._mock_client(lambda r: httpx.Response(404, json={'error': 'application_not_found'}, headers={'Cache-Control': 'no-store'}))
        with self.assertRaisesRegex(AccessDenied, 'KM_APPLICATION_NOT_FOUND'):
            c404.verification_application_progress(self.staff, 'VA-20261104-000032')

        # 5. Inconsistent DTO (hasExecutionCase=False with progressPercent=0) -> Fail-Closed
        bad_case = _case_progress_dto(hasExecutionCase=False, caseStatus=None, totalTasks=None, completedTasks=None, progressPercent=0, tasks=[], totalTaskCount=0)
        c_bad, _ = self._mock_client(lambda r: httpx.Response(200, json=bad_case, headers={'Cache-Control': 'no-store'}))
        with self.assertRaisesRegex(AccessDenied, 'KM_CASE_AUTHORITY_UNAVAILABLE'):
            c_bad.verification_application_progress(self.staff, 'VA-20261229-000034')

        # 6. RdApplicant IS permitted on Stage 4C (CSIT enforces own-only ACL)
        c_rd, _ = self._mock_client(lambda r: httpx.Response(200, json=_case_progress_dto(), headers={'Cache-Control': 'no-store'}), who=self.rd_user)
        self.assertEqual(c_rd.verification_application_progress(self.rd_user, 'VA-20261229-000034')['applicationNo'], 'VA-20261229-000034')

    # ---- 5. Routing separation & full ZoneAgent 0-LLM deterministic path ----

    def test_routing_separates_4a_4b_4c_cert_and_reports_with_zero_llm(self):
        env_on = {
            'KM_STAGE4_RESERVATION_LIVE': '1',
            'KM_STAGE4_CASE_PROGRESS_LIVE': '1',
            'KM_BUSINESS_PERIODS_JSON': '{"上午":["08:00","12:00"],"下午":["13:00","18:00"]}',
        }
        with patch.dict(os.environ, env_on, clear=False):
            # 4A stays equipment_live_status
            self.assertEqual(routing.route('DEV-KM-APTEST-20261209 現在誰在用？', None)['understanding']['operation'], 'equipment_live_status')
            # 4B equipment & environment availability -> equipment zone
            r4b = routing.route('DEV-KM-FSW-20261209 明天下午有沒有預約空檔？', None)
            self.assertEqual(r4b['understanding']['operation'], 'reservation_availability')
            self.assertEqual([z['id'] for z in r4b['zones']], ['equipment'])
            # 4B denied for external RdApplicant
            r4b_rd = routing.route('DEV-KM-FSW-20261209 明天下午有沒有預約空檔？', None, allowed_zone_ids=['wifi', 'mobile', 'broadband', 'csit', 'cert', 'equipment'], external=True)
            self.assertEqual(r4b_rd['intent'], 'denied')
            # 4C case progress -> csit zone (even when product model is mentioned!)
            r4c_id = routing.route('VA-20261229-000034 目前進度如何？', None)
            self.assertEqual(r4c_id['understanding']['operation'], 'case_progress')
            self.assertEqual([z['id'] for z in r4c_id['zones']], ['csit'])
            r4c_model = routing.route('CAM2301-RoHS-QGZ 的驗證申請進度如何？', None)
            self.assertEqual(r4c_model['understanding']['operation'], 'case_progress')
            # Certification progress stays unavailable (NEVER case_progress)
            rcert = routing.route('CAM2301 目前認證進度如何？', None)
            self.assertEqual(rcert['understanding']['operation'], 'certification_progress')
            self.assertEqual(rcert['capability']['status'], 'unavailable')
            # Historical test report & multimodal & Excel queries are NEVER hijacked by 4B/4C!
            self.assertEqual(routing.route('請說明 CAM2301 報告第 8 頁的測試架構圖與第 9 頁的 DUT 外觀圖片', None)['understanding']['operation'], 'test_report')
            self.assertNotIn(
                routing.route('RTM4100AH 在 US test 60dB 4M 條件下各 Channel 的 TX 與 RX Throughput 是多少？', None)['understanding']['operation'],
                {'reservation_availability', 'case_progress', 'equipment_live_status'},
            )
            # Reservation procedure stays static knowledge
            self.assertEqual(routing.route('設備預約與歸還規範流程是什麼？', None)['understanding']['operation'], 'reservation_procedure')

            # Full ZoneAgent deterministic execution (0 LLM calls, 0 RAG search)
            fake_client = Mock()
            fake_client.equipment_search.return_value = {'items': [], 'page': 1, 'pageSize': 5, 'hasMore': False}
            fake_client.equipment_reservation_availability.return_value = _eq_avail_dto()
            fake_client.environment_search.return_value = {'items': [], 'page': 1, 'pageSize': 20, 'hasMore': False, 'checkedAtUtc': _now_iso()}
            fake_client.verification_application_progress.return_value = _case_progress_dto()

            staff_ctx = AccessContext(
                principal=self.staff, verify_subject=lambda _: True, resolve=lambda *_: None,
                permissions=Permissions(external=False, km_role='admin'),
            )
            catalog = Mock(); catalog.search.return_value = []
            model = Mock(side_effect=AssertionError('LLM must not be called for deterministic Stage 4B/4C'))

            with knowledge_scope(staff_ctx), patch('src.csit_access.authority_client', return_value=fake_client):
                agent = ZoneAgent(catalog, model, wall_clock=lambda: NOW_FIXED)
                out4b = agent.answer(task_id='t4b', zone_label='equipment', zone_names=['equipment'], question='DEV-KM-FSW-20261209 明天下午有沒有預約空檔？', history=[], owner={}, file_records={}, emit=lambda e: None)
                self.assertEqual(out4b['stop_reason'], 'ok')
                self.assertEqual(out4b['budget']['model_attempts'], 0)
                self.assertIn('可預約', out4b['answer_main'])
                fake_client.equipment_reservation_availability.assert_called_once_with(
                    self.staff, 'DEV-KM-FSW-20261209', '2026-12-31T05:00:00Z', '2026-12-31T10:00:00Z'
                )

                # Empty CSIT environment list -> honest empty (0 LLM calls)
                out_env = agent.answer(task_id='t4b-env', zone_label='equipment', zone_names=['equipment'], question='目前有哪些測試環境可以預約？', history=[], owner={}, file_records={}, emit=lambda e: None)
                self.assertEqual(out_env['stop_reason'], 'empty')
                self.assertEqual(out_env['budget']['model_attempts'], 0)
                self.assertIn('沒有任何符合條件的測試環境群組', out_env['answer_main'])

                # Window > 31 days -> clarification without calling CSIT
                out_31d = agent.answer(task_id='t4b-31d', zone_label='equipment', zone_names=['equipment'], question='DEV-KM-FSW-20261209 2026-12-31 到 2027-02-15 有沒有預約空檔？', history=[], owner={}, file_records={}, emit=lambda e: None)
                self.assertEqual(out_31d['stop_reason'], 'clarification')
                self.assertIn('31 天', out_31d['answer_main'])

                out4c = agent.answer(task_id='t4c', zone_label='csit', zone_names=['csit'], question='查詢 VA-20261229-000034 的驗證案件進度', history=[], owner={}, file_records={}, emit=lambda e: None)
                self.assertEqual(out4c['stop_reason'], 'ok')
                self.assertEqual(out4c['budget']['model_attempts'], 0)
                self.assertIn('VA-20261229-000034', out4c['answer_main'])
                self.assertIn('LTE/5G OTA Throughput Test', out4c['answer_main'])

                # 404 other user's draft -> honest empty (0 LLM calls, 0 RAG search)
                fake_client.verification_application_progress.side_effect = AccessDenied('KM_APPLICATION_NOT_FOUND')
                out4c_404 = agent.answer(task_id='t4c-404', zone_label='csit', zone_names=['csit'], question='查詢 VA-20261104-000032 進度', history=[], owner={}, file_records={}, emit=lambda e: None)
                self.assertEqual(out4c_404['stop_reason'], 'empty')
                self.assertIn('查無此驗證申請單', out4c_404['answer_main'])

                # 503 outage -> Fail-Closed source_unavailable (0 LLM calls, 0 RAG search)
                fake_client.verification_application_progress.side_effect = AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')
                out4c_503 = agent.answer(task_id='t4c-503', zone_label='csit', zone_names=['csit'], question='查詢 VA-20261229-000034 進度', history=[], owner={}, file_records={}, emit=lambda e: None)
                self.assertEqual(out4c_503['stop_reason'], 'source_unavailable')
                self.assertIn('暫時無法確認', out4c_503['answer_main'])

            catalog.search.assert_not_called()
            model.assert_not_called()


if __name__ == '__main__':
    unittest.main()
