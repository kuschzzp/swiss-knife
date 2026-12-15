-- 官方入口在 POSTGRES_DB 指定的默认数据库执行本文件，且只对空数据目录执行一次。
-- 后续新建的业务数据库需要分别启用 vector；不修改 template1。
CREATE EXTENSION IF NOT EXISTS vector;
