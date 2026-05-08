ALTER TABLE user_practices DROP COLUMN pronunciation_type;
ALTER TABLE user_practices DROP COLUMN content;

CREATE TABLE IF NOT EXISTS user_practice_feedbacks (
    id                 BIGSERIAL NOT NULL,
    practice_id        BIGINT    NOT NULL,
    pronunciation_type VARCHAR   NULL,
    content            TEXT      NULL,
    created_at         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT PK_USER_PRACTICE_FEEDBACKS PRIMARY KEY (id),
    CONSTRAINT FK_USER_PRACTICE_FEEDBACKS_PRACTICE FOREIGN KEY (practice_id) REFERENCES user_practices (id)
);
