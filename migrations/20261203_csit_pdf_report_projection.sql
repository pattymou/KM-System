-- Prerequisite: versioned src/report_numeric/schema.sql, applied explicitly to isolated DEV.
BEGIN;
INSERT INTO km_test.metric_dictionary(metric_name,unit,kind,description) VALUES
 ('throughput','Mbps','measured','Throughput reported by source'),
 ('fail_count','count','reported_derived','Failure count reported by source'),
 ('evm','dB','measured','EVM reported by source'),
 ('aclr','dBc','measured','ACLR reported by source'),
 ('rx_sensitivity','dBm','measured','RX sensitivity reported by source'),
 ('ota_isolation','dB','measured','OTA isolation reported by source')
ON CONFLICT(metric_name) DO NOTHING;
COMMIT;
