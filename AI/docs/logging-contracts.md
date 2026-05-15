# 바른발음 — 로깅 / 관측성 Contracts (LS0)

본 문서는 후속 5개 워크스트림(LS1~LS5)이 따라야 할 **로깅 명세 동결본**이다. 모든 신규 로그 라인, MDC / contextvar 주입, JSON 직렬화, 메트릭 라벨, FE reporter payload는 본 문서의 규약을 100% 준수해야 한다.

본 문서의 단어 "MUST / MUST NOT / SHOULD / SHOULD NOT / MAY"는 RFC 2119를 따른다.

---

## 1. requestId 명세

### 1.1 핵심 규칙

| 항목 | 값 |
|---|---|
| 헤더명 (in / out) | `X-Request-Id` |
| 생성 알고리즘 | UUIDv4 |
| 길이 제한 (수신 시 허용) | 최대 64자, 빈 문자열 금지 |
| 형식 제한 | 자유 문자열 허용 — 외부 시스템 호환 위해 UUIDv4 강제하지 않음. 단 ASCII `[A-Za-z0-9\-_]`만 통과. 그 외 문자 1개라도 있으면 신규 발급으로 fallback |
| 발급 주체 | 들어오는 요청에 헤더 없으면 진입 지점(api-gateway 또는 ai-service FastAPI)이 발급 |
| 응답 echo | MUST. 모든 응답에 `X-Request-Id` 헤더 포함 |
| Downstream 전파 | MUST. core-service → ai-service WebClient/RestClient 호출, Kafka publish payload에 `requestId` 포함 (LS3가 schemaVersion=2 payload에 통합) |

### 1.2 발급 우선순위

```
요청 헤더 X-Request-Id 존재 + 형식 통과 → 그대로 사용
요청 헤더 X-Request-Id 존재 + 형식 위배 → 경고 로그 + 신규 발급
요청 헤더 X-Request-Id 부재             → 신규 발급
```

위배 시 로그 예시:
```json
{"level": "WARN", "logger": "...", "msg": "received malformed X-Request-Id, regenerated", "received": "...", "requestId": "<new uuid>"}
```

### 1.3 컴포넌트별 진입 지점

| 컴포넌트 | 진입 필터 | 비고 |
|---|---|---|
| api-gateway | `MdcRequestIdFilter` (OncePerRequestFilter, HIGHEST_PRECEDENCE) | 외부 클라이언트로부터 받음. Spring Cloud Gateway servlet (`spring-cloud-starter-gateway-server-webmvc`) |
| core-service | `MdcRequestIdFilter` (OncePerRequestFilter, HIGHEST_PRECEDENCE) | api-gateway가 보내는 헤더 그대로 채택. 없으면 발급 (방어적) |
| ai-service (FastAPI) | `RequestIdMiddleware` (LS3 신설) | Kafka consumer는 메시지 payload의 `requestId`를 contextvar에 바인딩 |
| speech-worker / conversation-worker | Kafka consumer 진입점 | 메시지 payload의 `requestId`를 contextvar에 바인딩, 없으면 발급 + 경고 로그 |

---

## 2. 도메인 식별자 카탈로그

| 식별자 | 의미 | 생성 시점 | 수명 | 로그 / MDC 필드명 |
|---|---|---|---|---|
| `requestId` | HTTP/메시지 단위 트레이싱 ID | 진입 시 발급 또는 헤더에서 채택 | 단일 요청 / 단일 메시지 처리 한정 | `requestId` |
| `jobId` | 비동기 작업(예: speech 채점) 단위 ID | core-service가 `POST /speech/records` 처리 시 발급 | 동기 응답 + Kafka topic 흐름 끝까지 | `jobId` |
| `userId` | 인증된 사용자 PK | JWT 파싱 후 | 요청 단위 | `userId` |
| `sessionId` | 대화형(conversation) 세션 PK | conversation 시작 시 | 세션 라이프타임 | `sessionId` |
| `wordIndex` | 발화 내 단어 인덱스 | 채점 결과 augment 시 | 해당 단어 처리 단위 | `wordIndex` |
| `syllableIndex` | 단어 내 음절 인덱스 | 채점 결과 augment 시 | 해당 음절 처리 단위 | `syllableIndex` |

### 식별자 규칙

- 식별자는 모두 작고 인덱스 가능한 스칼라(string / int)여야 함. nested 객체 금지
- `userId`는 익명 요청에서 `null`(필드 미포함) 또는 `"anonymous"` 중 컴포넌트가 일관되게 1개 선택. **본 contract에서는 익명 시 필드 미포함**으로 통일
- 같은 식별자는 같은 필드명을 써야 함 (예: `user_id` / `userId` 혼용 금지 — 항상 camelCase JSON 필드 `userId`)
- Spring MDC 키와 Python contextvar 이름은 §5 매핑표 참조

---

## 3. JSON Log Schema

### 3.1 필수 필드

```json
{
  "timestamp": "2026-05-15T08:32:11.482Z",
  "level":     "INFO",
  "logger":    "bareun_asr.inference",
  "msg":       "transcribe completed phoneme_token_count=42 mean_posterior=0.871"
}
```

| 필드 | 타입 | 비고 |
|---|---|---|
| `timestamp` | ISO 8601 UTC, 밀리초 포함 (`...Z`) | MUST |
| `level` | `ERROR` / `WARN` / `INFO` / `DEBUG` | MUST |
| `logger` | logger 이름 (Python은 `__name__`, Kotlin은 클래스 FQN) | MUST |
| `msg` | 한 줄 자유 텍스트. 사람이 grep할 수 있는 문장 | MUST |

### 3.2 컨텍스트 필드 (있으면 포함)

```json
{
  "requestId":    "f1...e7",
  "jobId":        "7b...3a",
  "userId":       "1234",
  "sessionId":    "...",
  "wordIndex":    3,
  "syllableIndex": 1
}
```

§2 카탈로그의 식별자가 contextvar / MDC에 바인딩되어 있으면 자동으로 포함. 없으면 필드 생략. **빈 문자열 금지.**

### 3.3 구조 필드 (extra)

```json
{
  "elapsedMs":    142,
  "phase":        "asr",
  "phonemeTokenCount": 42,
  "schemaVersion": 2,
  "status":       "DONE"
}
```

- 깊이 = 1 flat. nested 객체 금지
- 값은 스칼라(string / number / bool) 또는 짧은 리스트(`["rule","llm"]`)만 허용
- 자유 텍스트는 `msg` 1개로 한정. 진단용 긴 텍스트가 필요하면 `summary: "..."` 필드로 한 줄 요약만

### 3.4 금지 사항

| 금지 | 대안 |
|---|---|
| `audio`/`wav` 바이트 dump | `audioLengthSamples`, `sampleRate` 통계만 |
| logits / posterior ndarray dump | `meanPosterior`, `topK` 통계만 |
| 전체 `wordResults` JSON dump | `wordCount`, 실패 항목 인덱스 리스트 |
| JWT 본문 / refreshToken | userId만 |
| PII (이메일, 전화번호, 본명) | userId로 대체 |
| nested object | flat 풀어서 `parent.child` 키로 |
| 빈 문자열 / `None` 값 필드 | 필드 자체 생략 |

---

## 4. Log Level 정책

### 4.1 기본 원칙

| Level | 사용자 영향 | 자동 복구 | 운영팀 행동 |
|---|---|---|---|
| `ERROR` | 사용자에게 실패 노출 | 불가능 | 즉시 조사 |
| `WARN` | 사용자에게 노출 X (또는 degraded) | 가능 (fallback 발사) | 비율 모니터링 |
| `INFO` | 정상 | n/a | 평소 안 봄, 조사 시 grep |
| `DEBUG` | 정상 | n/a | env 활성화 시만 |

### 4.2 구체 예시

#### ERROR

- ai-service에서 LLM 호출이 룰 fallback조차 실패하여 사용자에게 빈 응답이 나갈 때
- DB 연결 영구 실패
- Kafka publish 재시도 한도 초과
- 5xx 응답을 사용자에게 반환하기 직전

```python
logger.error(
    "LLM feedback failed and rule fallback also empty — returning empty response",
    exc_info=True,
    extra={"jobId": job_id, "userId": user_id},
)
```

#### WARN

- `forced_align` 실패로 distortion 미진단 (자동 fallback)
- JWT expired / invalid / malformed
- schemaVersion auto-promote 발사 (v1 → v2)
- Kafka publish 재시도 1~N회 차
- 외부 API timeout 후 retry
- 입력 검증 실패 (4xx 반환)

```python
logger.warning(
    "forced_align failed, falling back to phoneme-only diagnosis",
    exc_info=True,
    extra={"jobId": job_id, "wordIndex": idx},
)
```

#### INFO

- 단계별 elapsed_ms (utterance/request/batch 단위)
- Kafka publish / consume (메시지 1건당 1회)
- 상태 전이 (`PENDING` → `IN_PROGRESS` → `DONE`)
- 외부 호출 시작 / 완료
- 인증 성공
- `augment_word_results` 단위별 source 통계 (rule/llm/fallback count)

```python
logger.info(
    "pipeline phase completed",
    extra={"phase": "asr", "elapsedMs": 142, "phonemeTokenCount": 42},
)
```

#### DEBUG

- GOP scores 분포 통계 (mean / std / min / max)
- posterior 평균
- 각 단계의 input/output 크기
- LLM prompt 길이, response 길이 (본문 X)

운영 기본 OFF. 활성화:
- Python: `BAREUN_LOG_LEVEL=DEBUG` 환경변수
- Spring: `local` profile + `logging.level.com.barnbarm=DEBUG`

### 4.3 핫 루프 가드 (재강조)

per-phoneme / per-frame / per-audio-sample 루프 안에 **어떤 레벨이든 로그 금지**. metric만 emit (LS4 책임). 로그는 unit 단위 (utterance / request / batch) 에서만.

---

## 5. MDC ↔ contextvars ↔ JSON 필드 매핑표

모든 식별자는 **하나의 정규 이름**을 가진다. 컴포넌트별 변환 규칙 (Spring MDC는 직접 키 사용, Python contextvar는 snake_case 변수명, JSON 출력 시 camelCase) 은 아래 표를 정답으로 둔다.

| 정규 이름 | Spring MDC key | Python contextvar (변수) | JSON 출력 필드 |
|---|---|---|---|
| Request ID | `requestId` | `request_id` | `requestId` |
| Job ID | `jobId` | `job_id` | `jobId` |
| User ID | `userId` | `user_id` | `userId` |
| Session ID | `sessionId` | `session_id` | `sessionId` |
| Word Index | `wordIndex` | `word_index` | `wordIndex` |
| Syllable Index | `syllableIndex` | `syllable_index` | `syllableIndex` |

규칙:
- Spring MDC key = JSON 출력 필드 (camelCase)
- Python contextvar는 PEP 8 따라 snake_case 변수명을 쓰되, JSON formatter가 camelCase로 변환해 출력 (`bareun_common.logging_util.JsonFormatter` 구현 참조)
- Spring 측은 `MDC.put("requestId", value)` 형태로 직접 사용
- Python 측은 `bind_request_id(value)` helper로 contextvar set → formatter가 camelCase 변환

### Kafka 메시지 payload에 requestId 포함

- LS3가 WS4 schemaVersion=2 payload에 `requestId` 필드 추가
- consumer는 메시지 받으면 contextvar에 바인딩 후 처리, 처리 후 reset (try/finally)
- 메시지 직렬화 키는 위 매핑표의 JSON 필드명 (`requestId`)

---

## 6. 헬퍼 / Stub 명세

### 6.1 Python (`bareun_common.logging_util`)

신설: `AI/packages/common/src/bareun_common/logging_util.py`

제공 API:

```python
from bareun_common.logging_util import (
    get_logger,
    configure_logging,
    bind_request_id, clear_request_id,
    bind_job_id, clear_job_id,
    bind_user_id, clear_user_id,
    bind_session_id, clear_session_id,
    JsonFormatter,
)

# 모듈 상단
logger = get_logger(__name__)

# 요청 진입
token = bind_request_id(rid)
try:
    ...
finally:
    clear_request_id(token)

# 부트
configure_logging(level="INFO", json=True)  # 명시 호출 시에만 동작
```

설계 원칙:
- import 부작용 0 — `configure_logging`은 명시 호출 시에만 root handler 설정
- 환경변수 `BAREUN_LOG_LEVEL` 존재 시 그 값으로 override
- `JsonFormatter`는 stdlib `logging.Formatter` 서브클래스. extra dict + bound contextvars + record 기본 필드(timestamp/level/logger/msg)를 평면 JSON으로 직렬화
- `bind_*` 함수는 `contextvars.Token` 반환 → caller가 try/finally에서 reset
- `bind_*` 가 `None` 받으면 noop (현재 컨텍스트 유지, token=None 반환). `clear_*`는 token이 None이면 noop

### 6.2 Spring stub

신설:
- `BE/core-service/src/main/kotlin/com/barnbarm/coreservice/global/logging/MdcRequestIdFilter.kt`
- `BE/api-gateway/src/main/kotlin/com/barnbarm/apigateway/filter/MdcRequestIdFilter.kt`

두 필터 모두 `OncePerRequestFilter` 서브클래스 (servlet 기반):
- api-gateway는 `spring-cloud-starter-gateway-server-webmvc`(servlet) 사용 — WebFlux 아님
- core-service는 표준 `spring-boot-starter-web`(servlet)

동작:
1. 요청에서 `X-Request-Id` 헤더 읽기
2. 형식 검증 (§1.1 형식 제한) — 통과하면 채택, 위배하면 신규 발급 + WARN 로그
3. 부재하면 신규 발급
4. `MDC.put("requestId", rid)` + 응답 헤더에 echo
5. try/finally로 `MDC.remove("requestId")`

본 작업 산출물은 **컴파일 통과 stub**. application*.yaml 등록 / Bean 순서 / DispatcherServlet에 wiring은 **LS2가 수행**.

### 6.3 logback JSON encoder 권장 라이브러리

LS2가 의존성을 추가할 때 다음 중 선택:

| 라이브러리 | 장점 | 단점 |
|---|---|---|
| `net.logstash.logback:logstash-logback-encoder` | 표준 사실상 dominant, MDC 자동 포함, customField/mdcKeyFieldName 풍부, 활발한 메인테넌스 | jar 약 350KB |
| `ch.qos.logback.contrib:logback-jackson` + `logback-json-classic` | Logback 공식 — 가벼움 | MDC 평면 포함 위해 추가 설정 필요, 최근 릴리스 적음 |

**권장**: `logstash-logback-encoder` (LS2가 채택). MDC 키를 그대로 top-level JSON 필드로 펼치는 `includeMdcKeyName` 설정이 본 contract와 일치.

---

## 7. Fallback 로깅 패턴 (Python / Kotlin)

### Python — silent except 박멸 패턴

**금지**:
```python
try:
    result = forced_align(...)
except Exception:
    return None  # NG: 무엇이 왜 실패했는지 흔적 없음
```

**필수**:
```python
try:
    result = forced_align(...)
except Exception:
    logger.warning(
        "forced_align failed, falling back to phoneme-only",
        exc_info=True,
        extra={"jobId": job_id, "wordIndex": word_idx},
    )
    return None
```

WS4 schemaVersion auto-promote 패턴:
```python
if _looks_like_v2_payload(payload) and payload.get("schemaVersion") != 2:
    logger.info(
        "auto-promoted schemaVersion v1 → v2",
        extra={
            "jobId": payload.get("jobId"),
            "detectedFields": sorted(set(payload.keys()) & V2_FIELDS),
        },
    )
    payload["schemaVersion"] = 2
```

### Kotlin — JWT 예외 분리 패턴

**금지**:
```kotlin
try {
    val claims = jwtProvider.parse(token)
    ...
} catch (e: Exception) {
    SecurityContextHolder.clearContext()  // NG: 만료인지 위조인지 알 수 없음
}
```

**필수** (LS2가 적용):
```kotlin
try {
    val claims = jwtProvider.parse(token)
    ...
} catch (e: ExpiredJwtException) {
    log.warn("JWT expired userId={} expAt={}", e.claims["sub"], e.claims.expiration)
    SecurityContextHolder.clearContext()
} catch (e: MalformedJwtException) {
    log.warn("JWT malformed reason={}", e.message)
    SecurityContextHolder.clearContext()
} catch (e: SecurityException) {
    log.warn("JWT signature invalid reason={}", e.message)
    SecurityContextHolder.clearContext()
} catch (e: Exception) {
    log.warn("JWT parse failed (unclassified) reason={}", e.message, e)
    SecurityContextHolder.clearContext()
}
```

Spring INFO 라인 (state 전이) 패턴:
```kotlin
log.info(
    "speech bookmark saved jobId={} userId={} feedbackCount={}",
    jobId, userId, feedbackCount,
)
```

---

## 8. 후속 워크스트림 가이드 (한 줄씩)

| 워크스트림 | 본 contracts 활용 방식 |
|---|---|
| **LS1** AI 패키지 | 각 모듈 상단 `logger = get_logger(__name__)`. silent except를 §7 Python 패턴으로 치환. 핫 루프 가드 §4.3 준수. `print()` 제거 |
| **LS2** Spring | `MdcRequestIdFilter` stub을 `application*.yaml` + `logback-spring.xml` 와 함께 활성화. JWT 예외를 §7 Kotlin 패턴으로 분리. logstash-logback-encoder 추가 |
| **LS3** Python services | `bareun_common.logging_util` 또는 미러본을 ai-service / speech-worker / conversation-worker에 도입. FastAPI `RequestIdMiddleware` 작성, Kafka consumer가 §1.3에 따라 contextvar 바인딩 |
| **LS4** 메트릭 | metric 라벨은 §2 카탈로그의 정규 이름 사용 (Spring MDC key와 일치). 핫 루프 metric emit만 허용 (§4.3) |
| **LS5** FE 관측성 | reporter payload에 `requestId`(응답 헤더 캡처) / `jobId` / `status` 포함. structured 필드 명명을 §2와 일치 |

---

## 9. 결정 사항 정리

| 결정 | 내용 | 근거 |
|---|---|---|
| 헤더명 | `X-Request-Id` | 업계 사실상 표준 (AWS ALB, GitHub, Stripe) |
| ID 형식 | UUIDv4 발급, 수신은 자유 ASCII 문자열 64자 이내 | 외부 시스템 호환 + 위변조 방지(64자 cap) |
| 형식 위배 시 | 새 UUID 발급 + WARN 로그 | silent drop 금지, 외부 인입 흔적 보존 |
| 익명 사용자 `userId` | 필드 미포함 | 빈 문자열 / `"anonymous"` 둘 다 grep 노이즈 |
| Kafka payload | `requestId` 필드 추가 | end-to-end correlation 핵심. LS3가 schemaVersion=2 payload에 통합 |
| api-gateway 필터 | `OncePerRequestFilter` (servlet) | `spring-cloud-starter-gateway-server-webmvc` 사용 중 — WebFlux 아님 |
| logback JSON encoder | `logstash-logback-encoder` | MDC 자동 펼침, 메인테넌스 활발 |
| Python JSON | stdlib `logging` + 커스텀 `JsonFormatter` | 추가 의존성 없음. LS3가 필요하면 `python-json-logger` 추가 가능 |

본 결정은 **본 PR 머지 시점에 동결**. 후속 워크스트림은 결정 변경 시 본 문서를 먼저 갱신해야 한다.
