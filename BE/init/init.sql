SELECT 'CREATE DATABASE barnbarm'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'barnbarm')\gexec
