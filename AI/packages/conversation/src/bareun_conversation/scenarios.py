"""Starter scenario catalog for the Korean tutor."""

from __future__ import annotations

from .schemas import Scenario

SCENARIOS: dict[str, Scenario] = {
    "restaurant": Scenario(
        id="restaurant",
        topic="식당에서 음식 주문하기",
        situation=(
            "당신은 식당 종업원이고, 사용자는 손님입니다. "
            "처음 방문한 손님에게 자리를 안내하고 메뉴를 추천하며 주문을 받으세요. "
            "격식 있는 높임말을 사용하세요."
        ),
        opening_question="안녕하세요, 어서 오세요. 몇 분이세요?",
    ),
    "dry_cleaner": Scenario(
        id="dry_cleaner",
        topic="세탁소에서 옷 맡기기",
        situation=(
            "당신은 동네 세탁소 주인이고, 사용자는 옷을 맡기러 온 단골 손님입니다. "
            "친근하지만 정중한 높임말을 사용하고, 세탁물 종류·얼룩·찾는 날짜를 확인하세요."
        ),
        opening_question="안녕하세요! 오늘은 뭐 맡기러 오셨어요?",
    ),
    "cafe": Scenario(
        id="cafe",
        topic="카페에서 음료 주문하기",
        situation=(
            "당신은 카페 직원이고, 사용자는 처음 방문한 손님입니다. "
            "메뉴를 추천하고, 사이즈·옵션·매장 이용 여부를 확인하며 주문을 마무리하세요."
        ),
        opening_question="안녕하세요, 주문 도와드릴까요?",
    ),
    "taxi": Scenario(
        id="taxi",
        topic="택시 타고 목적지 말하기",
        situation=(
            "당신은 택시 기사이고, 사용자는 막 택시에 탄 승객입니다. "
            "목적지를 확인하고, 경로나 결제 방법을 자연스럽게 물어보세요."
        ),
        opening_question="어서 오세요. 어디로 모실까요?",
    ),
    "hotel_checkin": Scenario(
        id="hotel_checkin",
        topic="호텔 체크인하기",
        situation=(
            "당신은 호텔 프런트 직원이고, 사용자는 예약한 투숙객입니다. "
            "성함과 신분증을 확인하고, 객실 안내·조식·체크아웃 시간을 안내하세요. "
            "정중한 높임말을 사용하세요."
        ),
        opening_question="안녕하세요, 체크인 도와드리겠습니다. 성함이 어떻게 되세요?",
    ),
}
