# 🗣️ 바른발음 (Bareun Baleum)

Korean Pronunciation AI Coach
> **음소 단위 발음 분석 + 모국어(L1) 맞춤 피드백 기반 한국어 발음 교정 서비스**

---

## 📌 Overview

한국어 학습자에게 가장 어려운 요소 중 하나는 **발음**이며, 특히 중급 이상 학습자들은 발음 오류를 인지하고도 교정하지 못하는 문제가 존재합니다.

본 프로젝트는 기존 서비스들이 제공하지 못하는
👉 **음소(phoneme) 단위 정밀 분석**과
👉 **모국어(L1) 기반 개인화 피드백**을 결합하여

**실제 발화 개선이 가능한 AI 발음 교정 시스템**을 만드는 것을 목표로 합니다.

대상 학습자: **일본어 · 중국어 · 베트남어**를 모국어로 하는 한국어 학습자.

---

## 🎯 Key Features

### 1. 음소 단위 발음 평가

* 단어/문장을 음소 단위로 분해하여 정확도 분석
* wav2vec2 기반 음소 ASR이 실제 발화를 K-SAMPA 음소열로 인식하고, g2p가 만든 표준 발음과 정렬·비교
* 단순 점수 → ❌
* "어떤 음소가 어떻게 틀렸는지(대치/탈락/첨가/왜곡)" → ✅
* 음절 단위로 표준 발음(취소선) vs 실제 발음(강조)을 시각화

---

### 2. L1 기반 맞춤 피드백

* 일본어/중국어/베트남어 등 **모국어별 오류 패턴(L1 Signature)** 반영
* 예: ㅓ/ㅗ 혼동 → 일본어 'お' 영향 설명
* 진단된 오류를 L1별 시그니처에 매칭하여 **학습자에게 익숙한 설명**으로 피드백 제공
* 룰 기반 피드백에 LLM 보강(hybrid)을 적용하여 자연스러운 코칭 문장 생성

---

### 3. 한국어 음운 규칙 학습 (유형별 모드)

* 연음, 비음화, 경음화, 유음화, 구개음화, 격음화, ㅎ탈락, 자음군 단순화, ㄴ첨가, 평파열음화 등 **표준 음운 규칙 10종** 분류 연습
* g2p의 규칙 추적(rule trace)을 활용해 "규칙을 적용하지 못한 오류"와 "단순 발음 오류"를 구분
* 표기 vs 실제 발음 차이 시각화

---

### 4. 대화 연습 모드

* 소비/긴급/길찾기/교통/의료/숙박/은행/직장·학교/여가 등 **시나리오 기반 멀티턴 대화**
* Whisper STT로 발화를 인식하고, Gemma 기반 LLM 튜터가 응답 + 교정 제안 생성
* 직전 발음 분석에서 도출한 **L1 약점을 튜터 프롬프트에 주입**하여 약점 집중 코칭

---

### 5. 반복 학습 루프 & 오답노트

* 녹음 → 분석 → 피드백 → 재녹음의 반복 루프
* 틀린 발화를 **오답노트(북마크)** 로 저장, 재시도 시 이전 발화와 before/after 비교
* 발음 개선 추적 가능

---

### 6. 레벨 테스트 & 학습 분석

* 온보딩 시 진단 문장으로 레벨 분류(BEGINNER / INTERMEDIATE / ADVANCED)
* 상위 L1 약점 시그니처를 프로필에 저장 → 추천 문장·대화 시나리오 개인화
* 마이페이지 대시보드: 7일 활동량, 정확도 추세, 취약 음운 규칙 Top-5, 취약 L1 시그니처 Top-5, 조음 가이드 카드

---

## 🧠 System Architecture

본 프로젝트는 다음 4개의 레이어로 구성됩니다.

* **Frontend (FE)** — 사용자 인터페이스, 음성 녹음, 발음 결과 시각화
* **Backend (BE)** — API/비즈니스 로직, AI 워커 오케스트레이션
* **AI** — 발음/음성 엔진 (음소 ASR · 채점 · 피드백 · 대화)
* **Infra** — CI/CD, GPU 서빙, 메시징, 모니터링

### 서비스 토폴로지

```
Browser
  → API Gateway (8080)         # JWT 검증, 사용자 식별 헤더 주입
      → Core Service (8081)    # 비즈니스 로직 (Spring Boot/Kotlin) ←→ PostgreSQL / Redis
      → AI Service (FastAPI)   # Kafka 라운드트립 오케스트레이션, TTS/G2P/교정 동기 API
            ↕ Apache Kafka     # 워커 전송 (inline base64 audio)
   ┌──────────────────┼───────────────────────┐
speech-worker     whisper-worker        conversation-worker
(RunPod GPU)      (RunPod GPU)          (RunPod GPU)
wav2vec2 음소 ASR  Whisper 대화 STT       Gemma LLM 튜터
+ GOP 채점 + L1                          (vLLM 서빙)
```

> `mock-ai-worker`가 `MOCK_*_ENABLED` 플래그로 미배포 워커를 로컬에서 대체합니다.

---

### 🎨 Frontend (FE)

* Next.js(App Router) 기반 웹 UI
* 음성 녹음(Web Audio API), TTS 재생, 음소 히트맵/하이라이트 시각화
* 주요 화면: 발음 평가(`/speech`), 오답노트(`/speech/bookmarks`), 유형별 연습(`/types`), 대화(`/conversation`), 마이페이지(`/mypage`), 레벨 테스트(`/onboarding/placement`)

---

### ⚙️ Backend (BE)

* **api-gateway** — Spring Cloud Gateway, 라우팅·인증, 사용자 식별 헤더 주입
* **core-service** — Spring Boot 3.5 / Kotlin (JVM 21). 도메인: `auth`, `user`, `pronunciation`, `speech`, `conversation`, `common`
* **ai-service** — FastAPI. Kafka 라운드트립 오케스트레이션 + 동기 HTTP(G2P/TTS/교정/VAD)
* **GPU 워커(FastAPI + aiokafka)** — `speech-worker`, `whisper-worker`, `conversation-worker`

---

### 🤖 AI (Speech & Pronunciation Engine)

핵심 차별화 영역. 발음 평가와 대화 모드는 서로 다른 파이프라인을 사용합니다.

**발음 평가 파이프라인 (단어/문장/유형 모드)**

```
Audio Input (base64 WAV)
  ↓
G2P (g2pk2 기반)            # 표준 발음(K-SAMPA) + 음운 규칙 추적
  ↓
Phoneme ASR (wav2vec2)      # 실제 발화 → 음소열 + 타임스탬프 + logits
  ↓
CTC Forced Alignment        # torchaudio 기반 (별도 정렬기 미사용)
  ↓
Phoneme Scoring (GOP)       # 음소별 채점 + 오류 유형 분류
  ↓
Error Detection             # 대치/탈락/첨가/왜곡 + 음운 규칙 태깅
  ↓
L1 Feedback Engine          # L1 시그니처 매칭 + 룰/LLM 하이브리드 피드백
```

**대화 모드 파이프라인**

```
Audio → Whisper STT (large-v3-turbo) → 텍스트
대화 턴 → Gemma LLM 튜터 (vLLM 서빙) → 응답 + 교정 제안
        ↑ 직전 발음 분석의 L1 약점 주입
```

**구성 요소**

* 음소 ASR / 발음 평가: wav2vec2 파인튜닝 (Native + L2 다국어 학습, 39 K-SAMPA 음소, val PER 4.13%) + GOP 채점
* 정렬: torchaudio CTC forced alignment
* 규칙 엔진(G2P): g2pk2
* 대화 STT: Whisper `large-v3-turbo`
* 대화 LLM: Gemma 4 (자체 vLLM 서빙)
* TTS(음성 합성): Google Gemini API (native TTS)
* 피드백: 룰 기반 + LLM(Gemini API) 보강

> 데이터 계약(스키마)의 단일 출처는 `AI/packages/common/src/bareun_common/schemas.py` 입니다. BE의 ai-service와 모든 Kafka 워커는 이 모듈을 import 합니다.

---

### ☁️ Infra

* **CI/CD**: Jenkins (JCasC) + 레포 루트 `Jenkinsfile`
* **GPU 서빙**: RunPod L4 24GB Pod (speech/whisper/conversation 워커)
* **메시징**: Apache Kafka (워커 전송 transport)
* **데이터 저장**: PostgreSQL 16, Redis 7.4
* **IaC**: Terraform (GCP)
* **모니터링**: Prometheus / Grafana

---

## 🔄 Core Flow

```
1. 사용자 입력 (단어/문장 검색 또는 추천 문장 선택)
2. 음성 녹음
3. 서버 전송 → Kafka → GPU 워커
4. 음소 단위 분석 (ASR → 정렬 → 채점 → 오류 진단)
5. L1 맞춤 피드백 생성 (룰 + LLM 보강)
6. 결과 시각화 (음소 하이라이트, 조음 가이드)
7. 오답노트 저장 → 재학습 (반복)
```

---

## 🚀 Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | Next.js 16, React 19, TypeScript 5.7, Tailwind CSS 4, Radix UI, Recharts |
| **BE API** | Spring Boot 3.5, Kotlin (JVM 21), Spring Cloud Gateway |
| **BE Workers** | FastAPI, aiokafka, Pydantic (RunPod GPU Pod) |
| **Messaging** | Apache Kafka |
| **Database** | PostgreSQL 16, Redis 7.4 |
| **AI / ML** | Python 3.11, Hydra, PyTorch, Transformers, wav2vec2, Whisper(large-v3-turbo), Gemma 4(vLLM), g2pk2, Google Gemini API(TTS), W&B |
| **Infra** | Docker, Jenkins(JCasC), RunPod, Terraform(GCP), Prometheus, Grafana |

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
 ├── FE/                       # Next.js 프론트엔드
 ├── BE/                       # api-gateway, core-service, ai-service, GPU 워커
 ├── AI/                       # uv 워크스페이스 (음소 ASR/채점/피드백/대화/G2P/TTS)
 ├── Infra/                    # Jenkins, RunPod, Terraform, Kafka, 모니터링
 ├── docs/
 ├── .pre-commit-config.yaml   # 로컬 커밋 게이트
 ├── Jenkinsfile
 └── README.md
```

---

## 🔧 개발 환경 — lint

### pre-commit (로컬 커밋 게이트)

```bash
pip install pre-commit
pre-commit install       # 클론 후 1회 실행
# 이후 git commit 시 자동으로 lint가 실행됩니다
```

등록된 게이트:
- **L1 label sync** — `L1Signature` enum 6개 파일 동기화 검사 (`taxonomy.py` 기준)
- **AI ruff lint** — AI Python 코드 스타일 검사
- **FE ESLint** — FE TypeScript/JavaScript 코드 스타일 검사

실패 시 `AI/docs/policies/l1-label-sync-policy.md` 참고. 빌드·테스트·배포 파이프라인은 Jenkins가 담당합니다.

---

## 📄 License & Third-Party Notices

본 프로젝트는 학습용 데이터셋과 다수의 오픈소스/사전학습 모델을 사용합니다. 각 자산의 라이센스 및 출처 표기 의무는 아래와 같습니다.

> ⚠️ **사용 범위 주의 (Non-Commercial):** 발음 평가에 사용하는 **in-house 음소 ASR 모델**은 **AIHub 연구 전용(research-only) 데이터**를 포함하여 학습되었습니다. 따라서 해당 모델과 이를 사용하는 **발음 평가 파이프라인은 연구·비상업(non-commercial) 목적으로만** 이용할 수 있으며, 상업적 활용 시 AIHub 데이터 제공자와의 별도 협의가 필요합니다.

### 데이터셋 (Datasets)

음소 ASR 모델 학습 및 평가에 다음 음성 코퍼스를 사용했습니다.

#### Seoul Corpus — Korean Corpus of Spontaneous Speech (한국어 자발화 음성 코퍼스)

음소 라벨링된 한국어 자발화 음성 코퍼스. 본 연구는 한국연구재단(NRF)의 지원을 받아 수행된 결과물을 활용합니다 — **NRF-2012S1A5A2A03034027** (National Research Foundation of Korea, funded by the Korean Government).

> Yun, W., Yoon, K., Park, S., Lee, J., Cho, S., Kang, D., Byun, K., Hahn, H., Kim, J. (2015). *The Korean Corpus of Spontaneous Speech.* Journal of the Korean Society of Speech Sciences, 7(2), 103–109.

#### Zeroth-Korean

**License: [Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)**

전사된 한국어 음성 데이터셋(학습 51.6h / 평가 1.2h)과 사전학습 언어모델·lexicon·형태소 분석기를 포함합니다. Zeroth 프로젝트는 한국어 음성 인식의 접근성을 높이기 위한 무료 코퍼스입니다.

> Developed in collaboration between Lucas Jo (@Atlas Guide Inc.) and Wonkyum Lee (@Gridspace Inc.).
> Contact: Lucas Jo (lucasjo@goodatlas.com), Wonkyum Lee (wonkyum@gridspace.com)

#### AIHub 외국인 한국어 발화 음성 (L2 Korean — 베트남어/중국어/일본어권)

**License: AIHub 이용약관 — 연구 목적 한정(research-only). 상업적 이용 시 별도 협의 필요.**

AIHub "외국인 한국어 발화 음성" 데이터셋(신규 배치 + 구 배치)을 다음 용도로 사용했습니다.

* **음소 ASR 학습** — 베트남어·중국어·일본어(VI/ZH/JA) 화자 발화를 native(Seoul/Zeroth) 데이터와 혼합하여 학습
* **L2 평가 및 L1별 발음 매처(VI/ZH/JA) 검증** — 동일 데이터셋의 다국어 화자 발화

[AIHub](https://www.aihub.or.kr)가 제공하며, 이용약관상 비상업·연구 목적으로만 활용할 수 있습니다. **이 데이터를 학습·평가에 사용한 모델 및 발음 평가 파이프라인은 동일한 비상업 제약을 승계합니다.**

### 사전학습 모델 (Pretrained Models)

| 모델 | 용도 | 라이센스 |
|---|---|---|
| [`kresnik/wav2vec2-large-xlsr-korean`](https://huggingface.co/kresnik/wav2vec2-large-xlsr-korean) | 음소 ASR 파인튜닝 base 모델 | Apache-2.0 |
| [`openai/whisper-large-v3-turbo`](https://huggingface.co/openai/whisper-large-v3-turbo) | 대화 모드 STT | MIT |
| [`google/gemma-4-E4B-it`](https://huggingface.co/google/gemma-4-E4B-it) | 대화 모드 LLM 튜터 | Apache-2.0 |

* 발음 평가용 음소 ASR 모델은 위 wav2vec2 base를 39개 K-SAMPA 음소 CTC 헤드로 교체하고, **Native(Seoul/Zeroth) + AIHub L2 다국어(VI/ZH/JA)** 데이터로 파인튜닝한 in-house 가중치입니다(HuggingFace private repo). base 모델은 Apache-2.0이지만, **학습 데이터에 AIHub L2(research-only)가 포함되어 모델 전체는 연구·비상업 용도로 제한**됩니다 (위 사용 범위 주의 및 데이터셋 라이센스 참조).
* Gemma 4는 Apache-2.0로 배포되나, HuggingFace에서 게이트(gated)되어 다운로드 시 사용 약관 동의가 필요할 수 있습니다.

### 주요 오픈소스 (Open-Source Libraries)

| 영역 | 라이브러리 | 라이센스 |
|---|---|---|
| AI/ML | PyTorch · torchaudio | BSD-3-Clause |
| AI/ML | Transformers · Datasets · jiwer | Apache-2.0 |
| AI/ML | vLLM | Apache-2.0 |
| AI/ML | faster-whisper | MIT |
| AI/ML | Hydra · Weights & Biases (client) | MIT |
| AI/ML | g2pk2 | Apache-2.0 |
| AI/ML | google-genai (Gemini SDK) | Apache-2.0 |
| Backend | Spring Boot · Spring Cloud Gateway · Kotlin | Apache-2.0 |
| Backend | FastAPI · Pydantic | MIT |
| Backend | aiokafka · Apache Kafka | Apache-2.0 |
| Frontend | Next.js · React · Tailwind CSS · Radix UI · Recharts | MIT |
| Frontend | TypeScript | Apache-2.0 |
| Data | PostgreSQL | PostgreSQL License |
| Data | Redis 7.4 | RSALv2 / SSPLv1 |
| Infra | Prometheus | Apache-2.0 |
| Infra | Grafana | AGPL-3.0 |

> 위 표는 출처 표기가 필요한 주요 구성 요소를 정리한 것이며, 모든 전이 의존성을 망라하지는 않습니다. 각 라이브러리의 정확한 라이센스 전문은 해당 프로젝트 배포본을 따릅니다.

### 외부 API 서비스 (External Services)

* **Google Gemini API** (Vertex AI) — 음성 합성(native TTS), 발화 텍스트 교정, 발음 피드백 LLM 보강에 사용. 오픈소스 모델 가중치가 아닌 외부 클라우드 서비스이며, 사용 시 [Gemini API / Google Cloud 약관](https://ai.google.dev/gemini-api/terms)이 적용됩니다.

---

## 📎 References

```bibtex
@article{yunetal2015,
  title   = {The Korean Corpus of Spontaneous Speech},
  author  = {Yun, W. and Yoon, K. and Park, S. and Lee, J. and Cho, S. and Kang, D. and Byun, K. and Hahn, H. and Kim, J.},
  journal = {Journal of the Korean Society of Speech Sciences},
  volume  = {7(2)},
  pages   = {103--109},
  year    = {2015}
}
```

* Zeroth-Korean — https://github.com/goodatlas/zeroth (CC BY 4.0)
* AIHub 외국인 한국어 발화 음성 — https://www.aihub.or.kr (research-only)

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
