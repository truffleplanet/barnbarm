SELECT 'CREATE DATABASE barnbarm'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'barnbarm')\gexec

CREATE TABLE IF NOT EXISTS users (
    id            BIGSERIAL    NOT NULL,
    email         VARCHAR      NOT NULL,
    password      VARCHAR      NOT NULL,
    nickname      VARCHAR      NOT NULL,
    image_url     VARCHAR      NULL DEFAULT NULL,
    profile_image_slots     INT NOT NULL DEFAULT 1,
    national_code VARCHAR      NULL,
    attendance_streak INT      NOT NULL DEFAULT 0,
    created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    role          VARCHAR      NULL,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    CONSTRAINT PK_USERS PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS attendance_histories (
    id              BIGSERIAL   NOT NULL,
    user_id         BIGINT      NOT NULL,
    attendance_date DATE        NOT NULL DEFAULT CURRENT_DATE,
    created_at      TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT PK_ATTENDANCE_HISTORIES PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS conversation_datasets (
    id               BIGSERIAL   NOT NULL,
    category         VARCHAR     NULL,
    subcategory      VARCHAR     NULL,
    example_sentence TEXT        NULL,
    created_at       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT PK_CONVERSATION_DATASETS PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS game_rooms (
    id          BIGSERIAL   NOT NULL,
    host_id     BIGINT      NOT NULL,
    access_code VARCHAR     NOT NULL,
    title       VARCHAR     NOT NULL,
    created_at  TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    closed_at   TIMESTAMP   NULL,
    CONSTRAINT PK_GAME_ROOMS PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS user_practices (
    id                     BIGSERIAL   NOT NULL,
    user_id                BIGINT      NOT NULL,
    user_pronunciation     VARCHAR     NULL,
    standard_pronunciation VARCHAR     NULL,
    pronunciation_type     VARCHAR     NULL,
    original_text          VARCHAR     NULL,
    content                TEXT        NULL,
    created_at             TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT PK_USER_PRACTICES PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS pronunciation_datasets (
    id                     BIGSERIAL   NOT NULL,
    pronunciation_type     VARCHAR     NULL,
    original_text          VARCHAR     NULL,
    standard_pronunciation VARCHAR     NULL,
    description            VARCHAR     NULL,
    created_at             TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT PK_PRONUNCIATION_DATASETS PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS user_game_scores (
    id         BIGSERIAL   NOT NULL,
    user_id    BIGINT      NOT NULL,
    game_type  VARCHAR     NULL,
    score      BIGINT      NULL,
    created_at TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT PK_USER_GAME_SCORES PRIMARY KEY (id)
);
