# 🗣️ 바른발음

Korean Pronunciation AI Coach
> **음소 단위 발음 분석 + 모국어(L1) 맞춤 피드백 기반 한국어 발음 교정 서비스**

---

## 📌 Overview

한국어 학습자에게 가장 어려운 요소 중 하나는 **발음**이며, 특히 중급 이상 학습자들은 발음 오류를 인지하고도 교정하지 못하는 문제가 존재합니다.

본 프로젝트는 기존 서비스들이 제공하지 못하는
👉 **음소(phoneme) 단위 정밀 분석**과
👉 **모국어 기반 개인화 피드백**을 결합하여

**실제 발화 개선이 가능한 AI 발음 교정 시스템**을 만드는 것을 목표로 합니다.

---

## 🎯 Key Features

### 1. 음소 단위 발음 평가

* 단어/문장을 음소 단위로 분해하여 정확도 분석
* 단순 점수 → ❌
* “어떤 음소가 어떻게 틀렸는지” → ✅

---

### 2. L1 기반 맞춤 피드백

* 일본어/베트남어 등 **모국어별 오류 패턴 반영**
* 예:

    * ㅓ/ㅗ 혼동 → 일본어 ‘お’ 영향 설명
* **사용자 언어로 피드백 제공**

---

### 3. 한국어 음운 규칙 학습 (문장 모드)

* 연음, 비음화, 경음화 등 자동 분석
* 표기 vs 실제 발음 차이 시각화

---

### 4. 반복 학습 루프

* 녹음 → 분석 → 피드백 → 재녹음
* 발음 개선 추적 가능

---

## 🧠 System Architecture

본 프로젝트는 다음 4개의 레이어로 구성됩니다.
- Frontend(FE)
- Backend(BE)
- AI
- Infra
- 
---

### 🎨 Frontend (FE)

* 사용자 인터페이스
* 음성 녹음 및 시각화
* 발음 결과 히트맵 표시

**예상 역할**

* Web / Mobile UI
* Audio Recording (Web Audio API)
* 결과 시각화 (Waveform, phoneme heatmap)

---

### ⚙️ Backend (BE)

* API 서버 및 비즈니스 로직 처리
* 사용자 세션 / 결과 관리

**주요 역할**

* 음성 업로드 처리
* 분석 요청 orchestration
* 결과 가공 및 응답

---

### 🤖 AI (Speech & Pronunciation Engine)

핵심 차별화 영역

**Pipeline**

```
Audio Input
  ↓
STT (Whisper)
  ↓
Forced Alignment (MFA)
  ↓
Phoneme Scoring (GOP)
  ↓
Error Detection
  ↓
L1 Feedback Engine
```

**구성 요소**

* STT: Whisper
* 음소 정렬: Montreal Forced Aligner
* 발음 평가: wav2vec2 기반 모델
* 규칙 엔진: g2pK
* 피드백: 룰 기반 + LLM(optional)

---

### ☁️ Infra

서비스 안정성과 확장성을 담당

**구성 방향**

* API / AI 서버 분리
* GPU/CPU 워크로드 분리
* 실시간 처리 vs 비동기 처리 분리

**예상 구성**

* Docker 기반 서비스 분리
* Nginx (Reverse Proxy)
* Monitoring (Prometheus, Grafana)
* Message Queue (Kafka / Redis)

---

## 🔄 Core Flow

```
1. 사용자 입력 (단어/문장 선택)
2. 음성 녹음
3. 서버 전송
4. 음소 단위 분석
5. L1 맞춤 피드백 생성
6. 결과 시각화
7. 재학습 (반복)
```

---

## 🧪 MVP Scope

### 🎯 Target

* 일본인 한국어 학습자 (L1 = Japanese)

---

### 📍 기능 범위

#### 1. Word Mode

* 최소 단위 발음 교정
* 주요 오류 케이스:

    * 모음 (ㅓ/ㅗ, ㅡ/ㅜ)
    * 평음/격음/경음
    * 종성 발음

---

#### 2. Sentence Mode

* 실제 발화 단위 연습
* 음운 규칙 포함:

    * 연음
    * 비음화
    * 경음화

---

## 🚀 Tech Stack

### Frontend

* (TBD) React / Vue / Mobile App

### Backend

* (TBD) Spring Boot / Node.js

### AI / Speech

* Whisper (STT)
* wav2vec2 (Pronunciation Scoring)
* Montreal Forced Aligner
* g2pK

### Infra

* Docker
* Nginx
* Prometheus / Grafana
* (Optional) Kafka / Redis

---

## 💡 Why This Project?

현재 한국어 학습 시장에는

* 음소 단위 분석 ❌
* L1 맞춤 피드백 ❌

이 결합된 서비스가 거의 없습니다.

이 프로젝트는
👉 **정확한 발음 분석 + 실제 개선 가능성**
👉 **AI 기반 개인화 학습 경험**

을 동시에 제공하는 것을 목표로 합니다.

---

## 📂 Repository Structure

```
root
 ├── FE/
 ├── BE/
 ├── AI/
 ├── Infra/
 ├── docs/
 ├── .pre-commit-config.yaml  # local dev lint gate
 ├── .gitlab-ci.yml           # GitLab CI lint + test
 └── README.md
```

## 🔧 개발 환경 — lint & CI

### pre-commit (로컬 커밋 게이트)

```bash
pip install pre-commit
pre-commit install       # 클론 후 1회 실행
# 이후 git commit 시 자동으로 lint가 실행됩니다
```

등록된 게이트:
- **L1 label sync** — `L1Signature` enum 6개 파일 동기화 검사 (taxonomy.py 기준)
- **AI ruff lint** — AI Python 코드 스타일 검사
- **FE ESLint** — FE TypeScript/JavaScript 코드 스타일 검사

실패 시 `AI/docs/l1-label-sync-policy.md` 참고.

### GitLab CI

MR 생성/업데이트 시 변경된 모듈에 해당하는 job만 실행됩니다:

| 단계 | job | 조건 |
|------|-----|------|
| lint | `ai-l1-label-sync` | L1 관련 파일 변경 |
| lint | `ai-ruff-lint` | `AI/**/*.py` 변경 |
| lint | `fe-eslint` | `FE/bareunbaleum/**` 변경 |
| test | `ai-tests` | `AI/**/*.py` 변경 |
| test | `be-ai-service-tests` | `BE/ai-service/**` 변경 |
| test | `be-speech-worker-tests` | `BE/speech-worker/**` 변경 |
| test | `be-conversation-worker-tests` | `BE/conversation-worker/**` 변경 |
| test | `be-core-service-tests` | `BE/core-service/src/**` 변경 |

빌드 및 배포는 기존 Jenkinsfile이 담당합니다.

---

## 📎 References

* 한국어 발음 학습 어려움 및 연구 자료
  (추가 예정)

---

## 👥 Team
<table>
  <tr>
    <td align="center">
      <img src="docs/images/이제민 캐릭터.jpg" width="120"/><br/>
      <b>이제민</b><br/>
      (팀장 / Infra)<br/>
      <a href="https://github.com/ejjem">GitHub</a>
    </td>
    <td align="center">
      <img src="docs/images/강승훈 캐릭터.jpg" width="120"/><br/>
      <b>강승훈</b><br/>
      (ML)<br/>
      <a href="https://github.com/truffleplanet">GitHub</a>
    </td>
    <td align="center">
      <img src="docs/images/김태완 캐릭터.jpg" width="120"/><br/>
      <b>김태완</b><br/>
      (BE)<br/>
      <a href="https://github.com/paladyn12">GitHub</a>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/전유연 캐릭터.jpg" width="120"/><br/>
      <b>전유연</b><br/>
      (BE)<br/>
      <a href="https://github.com/youyeon11">GitHub</a>
    </td>
    <td align="center">
      <img src="docs/images/권지민 캐릭터.jpg" width="120"/><br/>
      <b>권지민</b><br/>
      (FE)<br/>
      <a href="https://github.com/KoalaJimin">GitHub</a>
    </td>
    <td align="center">
      <img src="docs/images/김가은 캐릭터.jpg" width="120"/><br/>
      <b>김가은</b><br/>
      (FE/PM)<br/>
      <a href="https://github.com/gaeunji1">GitHub</a>
    </td>
  </tr>
</table>