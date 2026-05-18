/**
 * P3.14 — Articulation 가이드 텍스트 MVP.
 *
 * 결과 dialog의 phoneme 진단(``l1Signature``)에 매칭되는 짧은 한국어
 * 조음(motor) 가이드 카드를 노출하기 위한 정적 번들이다. 이미지/SVG
 * asset이 도착하기 전까지의 텍스트 폴백.
 *
 * 시그니처 키는 ``AI/packages/common/src/bareun_common/taxonomy.py``의
 * ``L1Signature`` enum value와 1:1 매칭. 매칭 누락 시 dialog에서 카드
 * 자체를 안 그리므로(조건부 렌더) 더하는 건 자유롭다. 빼는 건 신중히.
 *
 * 문구 작성 원칙:
 * - 4~6줄. 학습자가 한 번에 읽을 분량.
 * - 음성학 전문 용어(권설음, 측음, 무성무기음 등) 회피 — 일상어로 풀어 쓴다.
 * - 입 모양 / 혀 위치 / 호흡 / 흔한 실수 / 연습 큐 5필드 패턴.
 * - 한국어 ㄹ을 "혀끝을 윗니 뒤 잇몸에 댄다" 같이 손가락으로 짚을 수 있게.
 *
 * 빈도/우선순위 (``priority``):
 *   AI/docs/scoring-coverage-matrix.md cycle-3 hit 수 + ux-flow-audit.md
 *   고빈도 항목을 기준으로 ``core | common | edge`` 3단계. 카드 chip에 노출.
 */

/**
 * 한 시그니처에 대응하는 articulation 가이드 한 장.
 *
 * 모든 텍스트 필드는 한국어 평문. ``aria-label``/스크린리더용 별도 필드는
 * 없고, dialog 측에서 ``title`` + 본문을 그대로 읽힌다.
 */
export interface ArticulationGuide {
    /** ``L1Signature`` enum value 1:1 매칭. e.g. ``"VI_CODA_LIQUID_LOSS"``. */
    signature: string;
    /** L1 prefix(ZH/JA/VI). UI 정렬·필터링용. */
    l1: "ZH" | "JA" | "VI";
    /** 카드 제목. 학습자가 보는 첫 줄. */
    title: string;
    /** "입 모양" 한 줄. 입술/턱 위치 위주. */
    mouthShape: string;
    /** "혀 위치" 한 줄. 혀끝/혓등이 어느 부위에 닿거나 떠 있는지. */
    tonguePosition: string;
    /** "핵심 팁" — 한국어 발음의 본질을 한 줄로 요약. */
    keyTip: string;
    /** "흔한 실수" — 이 L1 학습자가 자주 하는 잘못된 산출. */
    commonMistake: string;
    /** "연습 큐" — 즉시 시도해볼 짧은 행동 지시. */
    practiceCue: string;
    /**
     * 우선순위 chip 라벨. ``core``는 코호트 hit 수 상위·UX gap 큰 항목,
     * ``common``은 흔히 나오지만 잡기 쉬운 항목, ``edge``는 드물거나
     * 부수적인 항목.
     */
    priority: "core" | "common" | "edge";
}

// ─── 중국어권 학습자 (ZH) ─────────────────────────────────────────────────────

const ZH_GUIDES: ArticulationGuide[] = [
    {
        signature: "ZH_LIQUID_RETROFLEX",
        l1: "ZH",
        title: "ㄹ 발음 — 혀를 말지 마세요",
        mouthShape: "입을 살짝 벌리고 입꼬리는 평평하게 둡니다.",
        tonguePosition: "혀끝을 윗니 바로 뒤 잇몸에 가볍게 한 번 댑니다. 혀는 절대 안쪽으로 말지 않습니다.",
        keyTip: "한국어 ㄹ은 중국어 'r'처럼 혀를 말지 않고, 'l'처럼 잇몸을 톡 치는 소리입니다.",
        commonMistake: "혀를 입천장 깊숙이 말아 'er(얼)' 같은 소리가 새어 나옵니다.",
        practiceCue: "'라라라'를 빠르게 반복하며 혀끝이 윗니 뒤에서 가볍게 튕기는지 확인하세요.",
        priority: "core",
    },
    {
        signature: "ZH_LARYNGEAL_3WAY_CONFUSION",
        l1: "ZH",
        title: "평음·경음·격음 — 호흡 양 구분",
        mouthShape: "세 소리 모두 입 모양은 비슷하지만, 입에서 나오는 바람의 세기가 다릅니다.",
        tonguePosition: "혀와 입천장의 접촉 위치는 동일합니다. 차이는 성대와 호흡 압력에 있습니다.",
        keyTip: "ㄱ(평)은 살짝, ㅋ(격)은 강한 입김으로 터지듯, ㄲ(경)은 목에 힘을 주고 입김 없이 짧게.",
        commonMistake: "ㄱ을 너무 약하게 내거나, ㅋ과 ㄲ을 똑같이 발음해 셋이 한 소리로 들립니다.",
        practiceCue: "손바닥을 입 앞에 대고 '가-카-까'를 반복 — ㅋ에서만 바람이 강하게 느껴져야 합니다.",
        priority: "core",
    },
    {
        signature: "ZH_ONSET_LARYNGEAL_OVERSHOOT",
        l1: "ZH",
        title: "어두 평음 — 힘을 빼세요",
        mouthShape: "입은 자연스럽게, 어깨와 목에는 힘을 주지 않습니다.",
        tonguePosition: "혀의 접촉은 평소대로, 다만 너무 단단하게 누르지 마세요.",
        keyTip: "한국어 어두의 ㄱ/ㄷ/ㅂ/ㅈ은 부드럽게 시작합니다. 중국어 'k/t/p'처럼 강하게 터뜨리지 않습니다.",
        commonMistake: "단어 첫 음을 항상 격음(ㅋ/ㅌ/ㅍ)이나 경음(ㄲ/ㄸ/ㅃ)처럼 세게 내버립니다.",
        practiceCue: "'가방'을 가볍게 한숨 쉬듯 시작 — 입김이 거의 안 느껴져야 정상입니다.",
        priority: "core",
    },
    {
        signature: "ZH_ASPIRATION_DEFICIT",
        l1: "ZH",
        title: "격음 — 강한 입김으로 터뜨리기",
        mouthShape: "입을 평소보다 조금 더 벌리고, 격음 앞에서 숨을 한 번 모읍니다.",
        tonguePosition: "혀의 접촉을 떼는 순간 강한 입김이 함께 나오도록 합니다.",
        keyTip: "ㅋ/ㅌ/ㅍ/ㅊ은 'h(ㅎ)' 한 박자가 동시에 터지는 느낌입니다.",
        commonMistake: "ㅋ을 ㄱ처럼 약하게 내서 평음과 구분이 안 됩니다.",
        practiceCue: "손바닥을 입 앞에 대고 '카, 타, 파'를 발음 — 손바닥에 바람이 확 닿아야 합니다.",
        priority: "common",
    },
    {
        signature: "ZH_CODA_OBSTRUENT_LOSS",
        l1: "ZH",
        title: "받침 ㄱ/ㄷ/ㅂ — 끝까지 막기",
        mouthShape: "받침에서 입을 닫거나 혀를 멈춥니다. 받침 뒤에 모음을 붙이지 않습니다.",
        tonguePosition: "ㄱ받침은 혓뿌리를 입천장 안쪽에, ㄷ받침은 혀끝을 윗니 뒤에, ㅂ받침은 두 입술을 붙여 멈춥니다.",
        keyTip: "받침은 '소리를 내는' 것이 아니라 '입 모양을 만들고 멈추는' 것입니다. 터뜨리지 않습니다.",
        commonMistake: "받침을 아예 안 내거나, 뒤에 '으' 모음을 붙여 '국' → '구', '밥' → '바부'처럼 됩니다.",
        practiceCue: "'국밥'을 천천히 — 'ㄱ'에서 혀가 멈추고, 'ㅂ'에서 입술이 닫힌 채 끝나야 합니다.",
        priority: "core",
    },
    {
        signature: "ZH_FINAL_STOP_RELEASE",
        l1: "ZH",
        title: "받침 — 터뜨리지 마세요",
        mouthShape: "받침에서 입 모양만 만들고 그대로 정지합니다. 바람을 내보내지 않습니다.",
        tonguePosition: "혀나 입술이 닿은 상태 그대로 유지 — 떼는 순간 소리가 새지 않게 합니다.",
        keyTip: "한국어 받침 ㄱ/ㄷ/ㅂ은 닫힌 채 끝납니다. 영어/중국어처럼 'k', 'p' 소리가 따로 들리지 않습니다.",
        commonMistake: "'밥'을 발음하고 입을 떼면서 'ㅡ' 모음이 새어 나옵니다.",
        practiceCue: "'밥'을 말하고 입술을 그대로 1초간 붙여둔 채 멈춰 보세요.",
        priority: "common",
    },
    {
        signature: "ZH_CODA_NASAL_CONFUSION",
        l1: "ZH",
        title: "받침 ㄴ·ㅁ·ㅇ — 입 모양으로 구분",
        mouthShape: "ㄴ: 입을 살짝 벌린 채. ㅁ: 두 입술을 꼭 다물고. ㅇ: 입을 자연스럽게 벌립니다.",
        tonguePosition: "ㄴ은 혀끝을 윗니 뒤 잇몸에, ㅁ은 혀를 어디에도 안 대고, ㅇ은 혓뿌리를 입천장 깊숙이 댑니다.",
        keyTip: "콧소리가 어디에서 막히는지가 핵심입니다. 입술(ㅁ), 혀끝(ㄴ), 혀뿌리(ㅇ) 세 위치를 구분하세요.",
        commonMistake: "셋이 비슷하게 들려 '강' '간' '감'을 구별 못합니다.",
        practiceCue: "'강-간-감'을 거울 보며 — 마지막 입 모양이 매번 달라야 합니다.",
        priority: "core",
    },
    {
        signature: "ZH_CODA_NASAL_MERGE_N_NG",
        l1: "ZH",
        title: "받침 ㄴ vs ㅇ — 혀끝 vs 혀뿌리",
        mouthShape: "두 경우 모두 입은 살짝 벌립니다. 입술은 닫지 않습니다.",
        tonguePosition: "ㄴ은 혀끝을 윗니 바로 뒤에, ㅇ은 혀뿌리를 입천장 깊숙이 댑니다.",
        keyTip: "혀의 '앞쪽'(ㄴ)과 '뒤쪽'(ㅇ) 중 어디서 막히는지를 의식하세요.",
        commonMistake: "둘을 같이 발음해 '신' = '싱' 처럼 들립니다.",
        practiceCue: "'신문' vs '싱크' — 첫 음절 끝에서 혀끝이 닿는지 안 닿는지 확인하세요.",
        priority: "common",
    },
    {
        signature: "ZH_VOWEL_EO_O_MERGER",
        l1: "ZH",
        title: "ㅓ vs ㅗ — 입술 모양 차이",
        mouthShape: "ㅓ는 입을 평평하게 벌립니다. ㅗ는 입술을 동그랗게 모읍니다.",
        tonguePosition: "ㅓ는 혀가 중간 높이, ㅗ는 혀가 조금 더 뒤로 갑니다.",
        keyTip: "입술이 동그랗냐(ㅗ), 평평하냐(ㅓ)가 가장 큰 차이입니다.",
        commonMistake: "둘 다 입술을 동그랗게 모아 '거기' = '고기'처럼 됩니다.",
        practiceCue: "거울 보며 '어' — 입꼬리가 옆으로 살짝 당겨져야 합니다. '오'에서는 입술이 동그래야 합니다.",
        priority: "core",
    },
    {
        signature: "ZH_VOWEL_EU_U_MERGER",
        l1: "ZH",
        title: "ㅡ vs ㅜ — 입술 펴기 vs 모으기",
        mouthShape: "ㅡ는 입술을 옆으로 평평하게 폅니다. ㅜ는 입술을 앞으로 동그랗게 모읍니다.",
        tonguePosition: "혀의 높이는 둘 다 위쪽으로 비슷합니다. 차이는 오로지 입술 모양입니다.",
        keyTip: "ㅡ는 '미소짓는 입', ㅜ는 '휘파람 부는 입'으로 기억하세요.",
        commonMistake: "둘 다 '우'처럼 입술을 모아서 '그림' = '구림'처럼 됩니다.",
        practiceCue: "'으-우-으-우' 반복 — 입술이 양옆으로 펴졌다 앞으로 모였다 해야 합니다.",
        priority: "core",
    },
    {
        signature: "ZH_VOWEL_HEIGHT_MERGER",
        l1: "ZH",
        title: "ㅜ vs ㅗ — 입 벌림 정도",
        mouthShape: "ㅜ는 입술을 작게 모읍니다. ㅗ는 입을 좀 더 크게 벌리며 동그랗게 합니다.",
        tonguePosition: "ㅜ는 혀가 입천장에 가깝게 올라갑니다. ㅗ는 혀가 더 아래에 있습니다.",
        keyTip: "둘 다 입술은 둥글지만, 턱이 얼마나 벌어졌는지가 다릅니다.",
        commonMistake: "둘을 같이 발음해 '국' = '곡'처럼 됩니다.",
        practiceCue: "손가락을 턱 아래에 대고 '우-오' — '오'에서 턱이 살짝 더 떨어져야 합니다.",
        priority: "common",
    },
    {
        signature: "ZH_VOWEL_EO_EU_CONFUSION",
        l1: "ZH",
        title: "ㅓ vs ㅡ — 턱 벌림 차이",
        mouthShape: "ㅓ는 입을 조금 벌리고 입술은 평평하게. ㅡ는 입을 거의 다물고 평평하게.",
        tonguePosition: "ㅓ는 혀가 중간 높이, ㅡ는 혀가 입천장에 가까이 올라갑니다.",
        keyTip: "입술 모양은 비슷하지만, 턱과 혀의 높이가 다릅니다.",
        commonMistake: "둘 다 평평한 입으로 발음해 '거기' = '그기'처럼 됩니다.",
        practiceCue: "'어-으' — '어'에서 입이 조금 더 벌어지고, '으'에서 거의 닫혀야 합니다.",
        priority: "edge",
    },
    {
        signature: "ZH_GLIDE_DROP",
        l1: "ZH",
        title: "ㅑ/ㅛ/ㅠ/ㅘ — 활음 잃지 마세요",
        mouthShape: "처음에 'ㅣ'(ㅑ/ㅕ/ㅛ/ㅠ) 또는 'ㅗ/ㅜ'(ㅘ/ㅝ) 입 모양으로 시작해 본모음으로 옮겨갑니다.",
        tonguePosition: "혀가 활음 위치에서 본모음 위치로 끊김 없이 미끄러져야 합니다.",
        keyTip: "이중모음은 두 모음을 한 음절에서 빠르게 잇는 소리예요. 앞 활음을 빼면 다른 단어가 됩니다.",
        commonMistake: "활음을 떨어뜨려 '야구' = '아구', '권' = '건'처럼 들립니다.",
        practiceCue: "'야' = '이-아'를 빠르게 잇는다고 생각하며 거울 보고 시작 입 모양 확인하세요.",
        priority: "common",
    },
];

// ─── 일본어권 학습자 (JA) ─────────────────────────────────────────────────────

const JA_GUIDES: ArticulationGuide[] = [
    {
        signature: "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE",
        l1: "JA",
        title: "받침 뒤 — 모음 넣지 마세요",
        mouthShape: "받침에서 입 모양을 만든 채로 멈춥니다. 뒤로 입을 더 움직이지 않습니다.",
        tonguePosition: "받침 ㄱ/ㄷ/ㅂ/ㄹ에서 혀나 입술을 그 자리에 고정합니다.",
        keyTip: "한국어 받침은 자음 하나로 끝납니다. 일본어처럼 뒤에 '우/오' 모음이 붙지 않습니다.",
        commonMistake: "'책' → '챠쿠', '입' → '이푸'처럼 받침 뒤에 모음이 따라옵니다.",
        practiceCue: "'책'을 말하고 입을 그대로 닫은 채 멈춰 보세요 — 1초간 침묵이 정상입니다.",
        priority: "core",
    },
    {
        signature: "JA_LIQUID_LATERAL",
        l1: "JA",
        title: "ㄹ 발음 — 어두는 톡, 받침은 멈춤",
        mouthShape: "입을 살짝 벌리고 자연스럽게 둡니다.",
        tonguePosition: "어두 ㄹ은 혀끝으로 윗니 바로 뒤 잇몸을 한 번 톡 치고 떼고, 받침 ㄹ은 같은 자리에 댄 채로 멈춥니다.",
        keyTip: "한국어 ㄹ은 일본어 'ら(ra)'의 두드림과 비슷하지만, 받침일 때는 혀를 떼지 않고 댄 채로 끝납니다.",
        commonMistake: "어두 ㄹ을 너무 약하게 내거나, 받침 ㄹ도 어두처럼 톡 치고 떼어 떨어뜨립니다.",
        practiceCue: "'라'는 한 번 톡, '말'은 혀끝을 댄 채로 1초 멈춰 보세요.",
        priority: "core",
    },
    {
        signature: "JA_LARYNGEAL_3WAY_CONFUSION",
        l1: "JA",
        title: "평음·경음·격음 — 호흡으로 구분",
        mouthShape: "입 모양은 세 소리 모두 비슷하지만 입에서 나오는 바람의 양이 다릅니다.",
        tonguePosition: "조음 위치는 같고 호흡과 성대 긴장도만 변화합니다.",
        keyTip: "평음(ㄱ)은 부드럽게, 격음(ㅋ)은 강한 바람, 경음(ㄲ)은 짧고 단단한 소리.",
        commonMistake: "세 소리가 모두 비슷한 일본어 'k'로 들립니다.",
        practiceCue: "'가-카-까'를 손바닥을 입 앞에 대고 — ㅋ에서만 바람이 강하게 느껴져야 합니다.",
        priority: "core",
    },
    {
        signature: "JA_HEAVY_ASPIRATION",
        l1: "JA",
        title: "격음 — 너무 세지 않게",
        mouthShape: "입은 자연스럽게, 어깨에는 힘을 주지 않습니다.",
        tonguePosition: "혀의 접촉을 떼면서 적당한 입김만 함께 내보냅니다.",
        keyTip: "ㅋ/ㅌ/ㅍ은 분명한 바람이 있지만, 영어 'kh'처럼 과하게 터뜨리지는 않습니다.",
        commonMistake: "격음을 너무 세게 내서 듣는 사람이 '카' 대신 '크하'로 들립니다.",
        practiceCue: "'카드'를 — 입 앞 손바닥에 짧고 분명한 한 번의 바람만 닿아야 합니다.",
        priority: "edge",
    },
    {
        signature: "JA_SIBILANT_TENSE_CONFUSION",
        l1: "JA",
        title: "ㅅ vs ㅆ — 혀끝 긴장도",
        mouthShape: "ㅅ은 입을 살짝, ㅆ은 입꼬리에 힘을 주고 좁힙니다.",
        tonguePosition: "둘 다 혀끝을 윗니 뒤로 보내지만, ㅆ에서는 혀에 더 힘을 주고 공기 통로를 좁힙니다.",
        keyTip: "ㅆ은 ㅅ보다 더 날카롭고 짧게 '쉿'하는 소리입니다.",
        commonMistake: "ㅆ을 ㅅ처럼 부드럽게 내서 '쌀' = '살'로 들립니다.",
        practiceCue: "'사다' vs '싸다' — ㅆ에서 입꼬리에 힘이 들어가는 게 느껴져야 합니다.",
        priority: "core",
    },
    {
        signature: "JA_GLIDE_DROP",
        l1: "JA",
        title: "이중모음 ㅑ/ㅕ/ㅛ/ㅠ/ㅖ — 짧은 활음 유지",
        mouthShape: "처음에 'ㅣ' 입 모양으로 시작해 바로 본모음 입 모양으로 옮겨갑니다.",
        tonguePosition: "혀가 'ㅣ' 위치에서 본모음 위치로 한 동작으로 미끄러져야 합니다.",
        keyTip: "ㅕ = ㅣ + ㅓ, ㅖ = ㅣ + ㅔ. 앞의 'ㅣ'를 빠르지만 빠뜨리지 않게.",
        commonMistake: "활음을 떨어뜨려 '여행' = '어행', '예' = '에'로 들립니다.",
        practiceCue: "'여' = '이-어'를 연결해서 말한다고 생각하며 천천히 시작하세요.",
        priority: "common",
    },
    {
        signature: "JA_CODA_NASAL_TO_N",
        l1: "JA",
        title: "받침 ㅁ vs ㄴ vs ㅇ — 세 위치 구분",
        mouthShape: "ㅁ은 입술을 꼭 다물고, ㄴ은 입을 살짝 벌리고, ㅇ은 입을 자연스럽게 벌립니다.",
        tonguePosition: "ㅁ은 혀를 어디에도 안 대고, ㄴ은 혀끝을 윗니 뒤에, ㅇ은 혀뿌리를 입천장 뒤쪽에 댑니다.",
        keyTip: "일본어 'ん'은 한 가지지만, 한국어 받침 비음은 입 모양과 혀 위치가 명확히 셋입니다.",
        commonMistake: "모두 일본어 'ん'처럼 'ㄴ'에 가깝게 발음해 '삼' = '산' = '상'으로 들립니다.",
        practiceCue: "'사람-사난-사랑' — 마지막 입 모양이 매번 달라야 합니다.",
        priority: "core",
    },
    {
        signature: "JA_CODA_NASAL_OMISSION",
        l1: "JA",
        title: "받침 비음 — 끝까지 코로 내기",
        mouthShape: "받침 위치(ㅁ/ㄴ/ㅇ)에서 입을 정지하고, 그동안 코로 소리가 새 나오게 합니다.",
        tonguePosition: "혀나 입술이 닿은 채로 유지, 비강(코)으로 통로를 열어 둡니다.",
        keyTip: "받침 비음은 모음 끝에 '코 울림'이 한 박자 더 붙는 느낌입니다.",
        commonMistake: "받침을 너무 짧게 끝내 거의 들리지 않습니다.",
        practiceCue: "'안녕'에서 '안'을 1초 길게 — 'ㄴ'을 유지하면서 콧속에서 울림이 느껴져야 합니다.",
        priority: "common",
    },
    {
        signature: "JA_VOWEL_EO_O_MERGER",
        l1: "JA",
        title: "ㅓ vs ㅗ — 입술 모양 차이",
        mouthShape: "ㅓ는 입술을 평평하게, ㅗ는 입술을 동그랗게 모읍니다.",
        tonguePosition: "혀는 둘 다 중간 정도 높이지만, ㅗ에서 입술이 모이면서 살짝 뒤로 갑니다.",
        keyTip: "입술이 동그란지(ㅗ) 평평한지(ㅓ)가 가장 큰 차이입니다.",
        commonMistake: "둘 다 일본어 'お'처럼 입술을 모아 '서울' = '소울'처럼 됩니다.",
        practiceCue: "거울 보며 '어' — 입꼬리가 옆으로 살짝 당겨져야 ㅓ가 됩니다.",
        priority: "common",
    },
    {
        signature: "JA_VOWEL_EU_U_MERGER",
        l1: "JA",
        title: "ㅡ vs ㅜ — 입술 펴기 vs 모으기",
        mouthShape: "ㅡ는 입술을 평평하게 펴고, ㅜ는 입술을 앞으로 동그랗게 모읍니다.",
        tonguePosition: "혀 높이는 둘 다 비슷합니다. 입술 모양만 다릅니다.",
        keyTip: "ㅡ는 '미소짓는 입', ㅜ는 '휘파람 입'으로 기억하세요.",
        commonMistake: "둘 다 일본어 'う'처럼 발음해 '그' = '구'처럼 됩니다.",
        practiceCue: "'으-우' 반복 — 입술이 좌우로 펴졌다 앞으로 모였다 해야 합니다.",
        priority: "common",
    },
    {
        signature: "JA_CODA_NASAL_FRONTING",
        l1: "JA",
        title: "받침 ㄴ vs ㅇ — 혀끝 vs 혀뿌리",
        mouthShape: "ㄴ에서는 입을 살짝 벌리고, ㅇ에서는 자연스럽게 둡니다.",
        tonguePosition: "ㄴ은 혀끝을 윗니 바로 뒤 잇몸에 분명히 댑니다. ㅇ은 혀끝은 떼고, 혀뿌리만 입천장 뒤쪽에 댑니다.",
        keyTip: "ㄴ은 '앞쪽 비음', ㅇ은 '뒤쪽 비음'. 혀의 어느 부위가 닿는지가 다릅니다.",
        commonMistake: "받침 ㄴ을 일본어 'ん'처럼 뒤쪽으로 가져가 '산' = '상', '반' = '방'으로 들립니다.",
        practiceCue: "'산-상'을 반복 — '산'에서 혀끝이 잇몸에 분명히 닿는지 확인하세요.",
        priority: "common",
    },
    {
        signature: "JA_VOWEL_FRONT_MERGER",
        l1: "JA",
        title: "ㅡ·ㅜ vs ㅣ — 입 좌우로 펴지 마세요",
        mouthShape: "ㅡ/ㅜ는 입을 좌우로 거의 펴지 않습니다. ㅣ는 입꼬리를 양옆으로 분명히 당깁니다.",
        tonguePosition: "ㅡ/ㅜ는 혀가 뒤쪽·중간에 있습니다. ㅣ는 혀를 앞으로 보내며 입천장에 가깝게 올립니다.",
        keyTip: "ㅡ는 '눈 좁혀 보는 입', ㅣ는 '활짝 미소 짓는 입'. 입꼬리가 펴지는 정도가 핵심.",
        commonMistake: "한국어 ㅡ/ㅜ가 어려워 모두 일본어 'い'에 가깝게 평탄화시켜 '그림' = '기림', '구두' = '기두'로 들립니다.",
        practiceCue: "거울 보며 '이-으' — '이'에서 입꼬리가 양옆으로 당겨지고, '으'에서 입이 좌우로 거의 안 펴져야 합니다.",
        priority: "common",
    },
];

// ─── 베트남어권 학습자 (VI) ───────────────────────────────────────────────────

const VI_GUIDES: ArticulationGuide[] = [
    {
        signature: "VI_CODA_LIQUID_LOSS",
        l1: "VI",
        title: "받침 ㄹ — 혀끝을 떼지 마세요",
        mouthShape: "입을 살짝 벌린 채 유지합니다.",
        tonguePosition: "혀끝을 윗니 바로 뒤 잇몸에 댄 채로 그대로 멈춥니다. 떼지 않습니다.",
        keyTip: "받침 ㄹ은 시작 ㄹ과 다릅니다 — 톡 치지 않고, 댄 채로 끝납니다.",
        commonMistake: "받침 ㄹ을 완전히 떨어뜨려 '말' = '마', '길' = '기'처럼 들립니다.",
        practiceCue: "'말'을 발음할 때 혀끝이 잇몸에 닿은 상태로 1초 멈춰 보세요.",
        priority: "core",
    },
    {
        signature: "VI_TENSE_CONSONANT_FAILURE",
        l1: "VI",
        title: "경음 ㄲ/ㄸ/ㅃ/ㅆ/ㅉ — 목에 힘을 주세요",
        mouthShape: "입을 평소처럼, 어깨와 목에 살짝 힘을 줍니다.",
        tonguePosition: "혀와 입천장의 접촉은 평음과 같은 위치지만, 더 단단하게 누릅니다.",
        keyTip: "경음은 바람을 내보내지 않고, 짧고 단단한 소리로 터뜨립니다. 성대를 잠근 채 시작합니다.",
        commonMistake: "경음을 평음처럼 부드럽게 내서 '딸' = '달', '빵' = '방'처럼 됩니다.",
        practiceCue: "손바닥을 입 앞에 대고 '깍' — 바람이 거의 안 느껴지면서도 분명한 소리가 나야 합니다.",
        priority: "core",
    },
    {
        signature: "VI_CODA_NASAL_MERGER",
        l1: "VI",
        title: "받침 ㄴ·ㅁ·ㅇ — 입 모양으로 구분",
        mouthShape: "ㄴ은 입을 살짝, ㅁ은 입술을 꼭 다물고, ㅇ은 입을 자연스럽게 벌립니다.",
        tonguePosition: "ㄴ은 혀끝을 윗니 뒤, ㅁ은 혀를 어디에도 안 대고, ㅇ은 혀뿌리를 입천장 뒤쪽에 댑니다.",
        keyTip: "비음이 어디서 막히는지가 핵심: 입술(ㅁ), 혀끝(ㄴ), 혀뿌리(ㅇ).",
        commonMistake: "받침이 잘 안 들리거나 셋이 비슷하게 들립니다.",
        practiceCue: "'밤-반-방'을 거울 보며 — 마지막 입 모양이 매번 분명히 달라야 합니다.",
        priority: "core",
    },
    {
        signature: "VI_VOWEL_BACK_MERGER",
        l1: "VI",
        title: "ㅓ·ㅡ·ㅗ·ㅏ — 입과 혀 위치 정리",
        mouthShape: "ㅏ: 입을 크게. ㅓ: 입은 중간. ㅗ: 입술을 동그랗게. ㅡ: 입을 거의 닫고 평평하게.",
        tonguePosition: "혀의 높이와 입의 벌어짐 정도가 모음을 구분합니다.",
        keyTip: "네 모음 모두 혀 뒤쪽에 가깝지만, 입의 벌어짐과 입술 모양이 모두 다릅니다.",
        commonMistake: "네 모음이 비슷하게 섞여 '거기' '고기' '그기' '가기'가 잘 구분 안 됩니다.",
        practiceCue: "'아-어-오-으'를 천천히 — 턱이 점점 닫히는 게 느껴져야 합니다.",
        priority: "core",
    },
    {
        signature: "VI_VOWEL_HEIGHT_MERGER",
        l1: "VI",
        title: "ㅜ vs ㅗ / ㅣ vs ㅔ — 턱 벌림 차이",
        mouthShape: "ㅜ/ㅣ는 입을 거의 닫고, ㅗ/ㅔ는 입을 좀 더 벌립니다.",
        tonguePosition: "ㅜ와 ㅣ는 혀가 입천장에 가깝게, ㅗ와 ㅔ는 혀가 좀 더 아래에 있습니다.",
        keyTip: "같은 줄에 있는 모음이라도 턱이 얼마나 벌어지는지가 다릅니다.",
        commonMistake: "둘을 같이 발음해 '굴' = '골', '비' = '베'처럼 들립니다.",
        practiceCue: "손가락을 턱 아래에 대고 '우-오', '이-에' — 두 번째 모음에서 턱이 더 떨어져야 합니다.",
        priority: "common",
    },
    {
        signature: "VI_DIPHTHONG_UI_FAILURE",
        l1: "VI",
        title: "ㅢ — 두 모음 연결",
        mouthShape: "처음에 'ㅡ' 입 모양(평평하게)으로 시작해 'ㅣ' 입 모양(살짝 미소)으로 빠르게 옮깁니다.",
        tonguePosition: "혀가 'ㅡ' 위치에서 'ㅣ' 위치로 한 번에 미끄러집니다.",
        keyTip: "ㅢ는 두 모음이 빠르게 이어진 하나의 소리입니다.",
        commonMistake: "ㅢ를 단순한 'ㅣ' 또는 'ㅡ' 하나로 발음합니다.",
        practiceCue: "'으-이' 연결을 점점 빠르게 — 마지막엔 한 음절로 들리게 합니다.",
        priority: "common",
    },
    {
        signature: "VI_ONSET_LARYNGEAL_OVERSHOOT",
        l1: "VI",
        title: "어두 평음 — 너무 세게 시작 X",
        mouthShape: "입에는 힘을 주지 않고 자연스럽게 시작합니다.",
        tonguePosition: "혀의 접촉은 부드럽게, 단단히 누르지 않습니다.",
        keyTip: "한국어 어두 ㄱ/ㄷ/ㅂ/ㅈ은 부드럽게 시작합니다. 경음(ㄲ)이나 격음(ㅋ)으로 강하게 시작하지 않습니다.",
        commonMistake: "단어 첫 음을 항상 경음처럼 짧고 단단하게 내거나, 격음처럼 강한 바람을 같이 냅니다.",
        practiceCue: "'가다'를 한숨 쉬듯 가볍게 — 첫 'ㄱ'이 거의 안 느껴지는 정도가 정상입니다.",
        priority: "core",
    },
    {
        signature: "VI_INITIAL_PLAIN_VOICED",
        l1: "VI",
        title: "어두 평음 — 성대 떨림 없이",
        mouthShape: "입을 자연스럽게 벌리며 시작합니다.",
        tonguePosition: "혀의 접촉은 짧게, 강하지 않게.",
        keyTip: "한국어 어두 ㄱ/ㄷ/ㅂ은 영어 'g/d/b'처럼 성대가 미리 떨리지 않습니다. 무성으로 시작합니다.",
        commonMistake: "어두 ㄱ을 'g'처럼 유성으로 발음해 한국 사람에게 어색하게 들립니다.",
        practiceCue: "'가다'를 말할 때 첫소리에서 목에 손을 대도 떨림이 거의 안 느껴져야 합니다.",
        priority: "common",
    },
];

// ─── 통합 export ─────────────────────────────────────────────────────────────

/**
 * 모든 articulation 가이드 — 시그니처 키로 즉시 조회 가능한 dict.
 *
 * dialog 측에서는 ``phonemeResults[i].l1Signature`` 값을 그대로 키로 사용해
 * 매칭되는 가이드만 추려 보여준다. 매칭 누락은 정상 — 모든 시그니처를
 * 다 커버하지 않아도 된다.
 */
export const ARTICULATION_GUIDES: Record<string, ArticulationGuide> = Object.fromEntries(
    [...ZH_GUIDES, ...JA_GUIDES, ...VI_GUIDES].map((g) => [g.signature, g]),
);

/**
 * 단일 시그니처로 가이드를 조회한다.
 *
 * 마이페이지 약점 패턴 카드나 단건 모달에서 시그니처 하나를 직접 넘길 때 사용.
 * 매칭 없으면 ``null`` 반환 — 호출자가 "가이드 없음" 분기를 처리하면 된다.
 *
 * @example
 *   const guide = getGuideBySignature("VI_CODA_LIQUID_LOSS");
 *   // → ArticulationGuide | null
 */
export function getGuideBySignature(signature: string): ArticulationGuide | null {
    return ARTICULATION_GUIDES[signature] ?? null;
}

/**
 * 가이드 무결성 통계. 번들 크기 점검이나 테스트에서 사용.
 *
 * @example
 *   import { GUIDE_STATS } from "@/features/articulation/data/phoneme-guides";
 *   console.log(GUIDE_STATS); // { total: 30, byL1: { ZH: 12, JA: 10, VI: 8 } }
 */
export const GUIDE_STATS = (() => {
    const all = [...ZH_GUIDES, ...JA_GUIDES, ...VI_GUIDES];
    const byL1: Record<"ZH" | "JA" | "VI", number> = { ZH: 0, JA: 0, VI: 0 };
    for (const g of all) byL1[g.l1]++;
    return { total: all.length, byL1 } as const;
})();

/**
 * 주어진 L1 시그니처 목록에 매칭되는 가이드만 추려 반환한다.
 *
 * - 중복 시그니처는 1회만 노출한다.
 * - ``priority``(core → common → edge) 순으로 정렬해 핵심 가이드가 위에 오도록.
 * - ``maxCount``로 노출 상한을 둔다 — dialog 정보 과부하 방지.
 *
 * @param signatures - 결과 dialog에서 추출한 ``l1Signature`` 배열.
 * @param maxCount - 노출 상한 (기본 3개).
 */
export function selectArticulationGuides(
    signatures: ReadonlyArray<string | null | undefined>,
    maxCount: number = 3,
): ArticulationGuide[] {
    const priorityRank: Record<ArticulationGuide["priority"], number> = {
        core: 0,
        common: 1,
        edge: 2,
    };

    const seen = new Set<string>();
    const matched: ArticulationGuide[] = [];

    for (const sig of signatures) {
        if (!sig || seen.has(sig)) continue;
        const guide = ARTICULATION_GUIDES[sig];
        if (!guide) continue;
        seen.add(sig);
        matched.push(guide);
    }

    matched.sort((a, b) => priorityRank[a.priority] - priorityRank[b.priority]);
    return matched.slice(0, maxCount);
}
