export const PRESET_CATEGORIES = [
  "IT 리뷰",
  "게임",
  "요리",
  "먹방",
  "뷰티",
  "패션",
  "재테크/경제",
  "브이로그",
  "운동/건강",
  "여행",
] as const;

export const CATEGORY_SUBCATEGORIES: Record<string, readonly string[]> = {
  "IT 리뷰": ["스마트폰", "노트북·태블릿", "AI·앱", "주변기기·가젯", "가전·데스크셋업"],
  게임: ["신작·스팀", "롤·발로란트", "모바일 게임", "콘솔·닌텐도", "공략·티어표"],
  요리: ["자취·초간단", "집밥·반찬", "다이어트 요리", "에어프라이어", "디저트·베이킹"],
  먹방: ["편의점 신상", "맛집 탐방", "디저트·카페", "프랜차이즈 신메뉴", "ASMR·야식"],
  뷰티: ["스킨케어", "메이크업", "올리브영 추천템", "향수·바디", "헤어·그루밍"],
  패션: ["데일리 코디", "아우터·계절룩", "신발·스니커즈", "하울·브랜드", "가방·액세서리"],
  "재테크/경제": ["주식·ETF", "부동산·청약", "저축·절약", "세금·연금", "경제 이슈"],
  브이로그: ["직장인 일상", "자취·살림", "대학생·공부", "카페·주말", "모닝·나이트 루틴"],
  "운동/건강": ["헬스·근력", "다이어트 식단", "러닝·유산소", "홈트·스트레칭", "건강관리·영양"],
  여행: ["일본 여행", "국내 여행", "동남아·휴양", "유럽·미주", "숙소·호캉스·꿀팁"],
};

const CATEGORY_ALIAS_MATCHERS: Array<{ pattern: RegExp; key: keyof typeof CATEGORY_SUBCATEGORIES }> = [
  { pattern: /it|테크|전자|가젯|스마트폰|노트북/i, key: "IT 리뷰" },
  { pattern: /게임|e스포츠|스팀|닌텐도|롤|발로란트/i, key: "게임" },
  { pattern: /요리|레시피|집밥|반찬|베이킹/i, key: "요리" },
  { pattern: /먹방|맛집|편의점|디저트|asmr/i, key: "먹방" },
  { pattern: /뷰티|화장품|메이크업|스킨케어|올리브영|향수|그루밍/i, key: "뷰티" },
  { pattern: /패션|코디|룩북|의류|스니커즈|아우터|하울/i, key: "패션" },
  { pattern: /재테크|경제|주식|투자|부동산|금융|etf/i, key: "재테크/경제" },
  { pattern: /브이로그|vlog|일상|루틴|자취/i, key: "브이로그" },
  { pattern: /운동|건강|헬스|다이어트|러닝|피트니스|홈트/i, key: "운동/건강" },
  { pattern: /여행|호캉스|캠핑|트래블/i, key: "여행" },
];

export function resolveCategoryKey(category: string): string | null {
  const cleaned = category.trim().replace(/^(남성|남자|여성|여자)\s+/, "");
  if (!cleaned) return null;
  if (cleaned in CATEGORY_SUBCATEGORIES) {
    return cleaned;
  }
  const matched = CATEGORY_ALIAS_MATCHERS.find((entry) => entry.pattern.test(cleaned));
  return matched ? matched.key : null;
}

export function getSubcategoriesForCategory(category: string): readonly string[] {
  const key = resolveCategoryKey(category);
  return key ? CATEGORY_SUBCATEGORIES[key] : [];
}
