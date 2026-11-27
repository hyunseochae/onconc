import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Onconc — 크리에이터 벤치마킹 & 리스크 감지",
  description:
    "멀티 에이전트 기반 유튜브 트렌드 추천, 멀티모달 영상 분석, 벤치마킹 대본 생성 및 나락/리스크 사전 감지 서비스",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
