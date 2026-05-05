INSERT INTO pronunciation_datasets (pronunciation_type, original_text, standard_pronunciation, description)
VALUES

-- 평파열음화 (CODA_NEUTRALIZATION)
('CODA_NEUTRALIZATION', '낫', '낟', '받침 ㅅ이 음절 끝에서 평파열음 ㄷ으로 중화'),
('CODA_NEUTRALIZATION', '낮', '낟', '받침 ㅈ이 음절 끝에서 평파열음 ㄷ으로 중화'),
('CODA_NEUTRALIZATION', '꽃', '꼳', '받침 ㅊ이 음절 끝에서 평파열음 ㄷ으로 중화'),
('CODA_NEUTRALIZATION', '부엌', '부억', '받침 ㅋ이 음절 끝에서 평파열음 ㄱ으로 중화'),
('CODA_NEUTRALIZATION', '앞', '압', '받침 ㅍ이 음절 끝에서 평파열음 ㅂ으로 중화'),

-- 비음화 (NASALIZATION)
('NASALIZATION', '국물', '궁물', '받침 ㄱ이 비음 ㅁ 앞에서 ㅇ으로 교체'),
('NASALIZATION', '입문', '임문', '받침 ㅂ이 비음 ㅁ 앞에서 ㅁ으로 교체'),
('NASALIZATION', '닫는', '단는', '받침 ㄷ이 비음 ㄴ 앞에서 ㄴ으로 교체'),
('NASALIZATION', '박물관', '방물관', '받침 ㄱ이 비음 ㅁ 앞에서 ㅇ으로 교체'),
('NASALIZATION', '먹는', '멍는', '받침 ㄱ이 비음 ㄴ 앞에서 ㅇ으로 교체'),

-- 유음화 (LATERALIZATION)
('LATERALIZATION', '신라', '실라', 'ㄴ이 ㄹ 앞에서 ㄹ로 교체'),
('LATERALIZATION', '난로', '날로', 'ㄴ이 ㄹ 앞에서 ㄹ로 교체'),
('LATERALIZATION', '진리', '질리', 'ㄴ이 ㄹ 앞에서 ㄹ로 교체'),
('LATERALIZATION', '천리', '철리', 'ㄴ이 ㄹ 앞에서 ㄹ로 교체'),
('LATERALIZATION', '광한루', '광할루', 'ㄴ이 ㄹ 뒤에서 ㄹ로 교체'),

-- 구개음화 (PALATALIZATION)
('PALATALIZATION', '굳이', '구지', 'ㄷ이 이 모음 앞에서 ㅈ으로 교체'),
('PALATALIZATION', '맏이', '마지', 'ㄷ이 이 모음 앞에서 ㅈ으로 교체'),
('PALATALIZATION', '같이', '가치', 'ㅌ이 이 모음 앞에서 ㅊ으로 교체'),
('PALATALIZATION', '밭이', '바치', 'ㅌ이 이 모음 앞에서 ㅊ으로 교체'),
('PALATALIZATION', '해돋이', '해도지', 'ㄷ이 이 모음 앞에서 ㅈ으로 교체'),

-- 거센소리되기 (ASPIRATION)
('ASPIRATION', '놓다', '노타', 'ㅎ + ㄷ → ㅌ으로 축약'),
('ASPIRATION', '각하', '가카', 'ㄱ + ㅎ → ㅋ으로 축약'),
('ASPIRATION', '잡혀', '자펴', 'ㅂ + ㅎ → ㅍ으로 축약'),
('ASPIRATION', '맞히다', '마치다', 'ㄷ + ㅎ → ㅌ으로 축약 후 구개음화'),
('ASPIRATION', '입학', '이팍', 'ㅂ + ㅎ → ㅍ으로 축약'),

-- 된소리되기 (TENSIFICATION)
('TENSIFICATION', '국밥', '국빱', '받침 ㄱ 뒤의 예사소리 ㅂ이 된소리 ㅃ으로 교체'),
('TENSIFICATION', '학교', '학꾜', '받침 ㄱ 뒤의 예사소리 ㄱ이 된소리 ㄲ으로 교체'),
('TENSIFICATION', '닭장', '닥짱', '받침 ㄱ 뒤의 예사소리 ㅈ이 된소리 ㅉ으로 교체'),
('TENSIFICATION', '갑자기', '갑짜기', '받침 ㅂ 뒤의 예사소리 ㅈ이 된소리 ㅉ으로 교체'),
('TENSIFICATION', '넓다', '널따', '받침 ㄼ 단순화 후 예사소리 ㄷ이 된소리 ㄸ으로 교체'),

-- ㅎ탈락 (H_DELETION)
('H_DELETION', '좋아', '조아', '어간 끝 ㅎ이 모음 어미 앞에서 탈락'),
('H_DELETION', '낳아', '나아', '어간 끝 ㅎ이 모음 어미 앞에서 탈락'),
('H_DELETION', '쌓아', '싸아', '어간 끝 ㅎ이 모음 어미 앞에서 탈락'),
('H_DELETION', '많아', '마나', '어간 끝 ㅎ이 모음 어미 앞에서 탈락'),
('H_DELETION', '닳아', '다라', '어간 끝 ㅎ이 모음 어미 앞에서 탈락'),

-- 자음군단순화 (CLUSTER_SIMPLIFICATION)
('CLUSTER_SIMPLIFICATION', '닭', '닥', '겹받침 ㄺ에서 ㄹ 탈락'),
('CLUSTER_SIMPLIFICATION', '흙', '흑', '겹받침 ㄺ에서 ㄹ 탈락'),
('CLUSTER_SIMPLIFICATION', '삶', '삼', '겹받침 ㄻ에서 ㄹ 탈락'),
('CLUSTER_SIMPLIFICATION', '여덟', '여덜', '겹받침 ㄼ에서 ㅂ 탈락'),
('CLUSTER_SIMPLIFICATION', '읽다', '익따', '겹받침 ㄺ에서 ㄹ 탈락 후 된소리되기'),

-- ㄴ첨가 (N_INSERTION)
('N_INSERTION', '솜이불', '솜니불', '합성어에서 자음 뒤 이 앞에 ㄴ 삽입'),
('N_INSERTION', '색연필', '생년필', '합성어에서 자음 뒤 여 앞에 ㄴ 삽입'),
('N_INSERTION', '꽃잎', '꼰닙', '합성어에서 자음 뒤 이 앞에 ㄴ 삽입 후 비음화'),
('N_INSERTION', '앞일', '암닐', '합성어에서 자음 뒤 이 앞에 ㄴ 삽입 후 비음화'),
('N_INSERTION', '막일', '망닐', '합성어에서 자음 뒤 이 앞에 ㄴ 삽입 후 비음화'),

-- 연음 법칙 (RESYLLABIFICATION)
('RESYLLABIFICATION', '먹어', '머거', '받침 ㄱ이 뒤 음절 모음 앞에서 초성으로 연음'),
('RESYLLABIFICATION', '밥이', '바비', '받침 ㅂ이 뒤 음절 모음 앞에서 초성으로 연음'),
('RESYLLABIFICATION', '옷이', '오시', '받침 ㅅ이 뒤 음절 모음 앞에서 초성으로 연음'),
('RESYLLABIFICATION', '꽃을', '꼬츨', '받침 ㅊ이 뒤 음절 모음 앞에서 초성으로 연음'),
('RESYLLABIFICATION', '닭이', '달기', '겹받침 ㄺ에서 ㄱ이 뒤 음절 초성으로 연음');