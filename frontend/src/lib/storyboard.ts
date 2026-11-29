import type { AnalysisReport, KeyframeMeta, SectionBreakdown, TranscriptSegment } from "@/types/api";

export interface BuiltStoryboardScene {
  index: number;
  outputStart: number;
  outputEnd: number;
  sourceSec: number;
  sourceEndSec: number;
  section?: SectionBreakdown;
  keyframe?: KeyframeMeta;
  utterance: string;
  sceneTitle: string;
  originalAnalysis: string;
  filmingIdea: string;
  narration: string;
  caption: string;
}

export interface BuildStoryboardParams {
  report: AnalysisReport;
  sourceDuration: number;
  appliedLength: number;
  sceneCount: number;
  effectiveFormat: "shorts" | "longform";
}

function clock(value: number): string {
  const seconds = Math.max(0, Math.floor(value));
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function cleanText(text?: string | null): string {
  return (text || "").replace(/\s+/g, " ").trim();
}

function truncateText(text: string, maxLen: number): string {
  const normalized = cleanText(text);
  if (normalized.length <= maxLen) return normalized;
  return `${normalized.slice(0, maxLen).trimEnd()}…`;
}

function pickUtteranceSnippet(utterance: string, maxLen = 46): string {
  const normalized = cleanText(utterance);
  if (!normalized) return "";
  return truncateText(normalized, maxLen);
}

function chooseUniqueKeyframes(
  sortedFrames: KeyframeMeta[],
  windows: Array<{ start: number; end: number; mid: number }>,
  effectiveDuration: number,
): Array<KeyframeMeta | undefined> {
  const n = windows.length;
  if (!sortedFrames.length) return Array.from({ length: n }, () => undefined);

  const totalFrames = sortedFrames.length;
  if (totalFrames >= n) {
    const chosen: Array<KeyframeMeta | undefined> = [];
    let prevIdx = -1;
    const minTimeGap = Math.min(1.5, Math.max(0.5, (effectiveDuration / Math.max(1, n)) * 0.35));

    for (let i = 0; i < n; i += 1) {
      const minIdx = prevIdx + 1;
      const maxIdx = totalFrames - (n - i);
      const win = windows[i];
      const targetTime =
        i === 0
          ? Math.min(win.mid, win.start + (win.end - win.start) * 0.35)
          : i === n - 1
            ? win.start + (win.end - win.start) * 0.65
            : win.mid;

      const prevTime = prevIdx >= 0 ? sortedFrames[prevIdx].timestamp_sec : -Infinity;
      let bestIdx = minIdx;
      let bestScore = Infinity;

      for (let idx = minIdx; idx <= maxIdx; idx += 1) {
        const frame = sortedFrames[idx];
        const dist = Math.abs(frame.timestamp_sec - targetTime);
        // 바로 이전 장면과 0.5~1.5초 이내로 너무 붙은 프레임에는 페널티 부여
        const tooClosePenalty = prevIdx >= 0 && frame.timestamp_sec - prevTime < minTimeGap ? 6 : 0;
        const score = dist + tooClosePenalty;
        if (score < bestScore) {
          bestScore = score;
          bestIdx = idx;
        }
      }

      chosen.push(sortedFrames[bestIdx]);
      prevIdx = bestIdx;
    }
    return chosen;
  }

  // 추출된 키프레임 수가 장면 수보다 적은 경우에도 마지막 두 장면은 가능한 한 서로 다른 프레임 배정
  const chosen: Array<KeyframeMeta | undefined> = [];
  for (let i = 0; i < n; i += 1) {
    let idx = Math.min(totalFrames - 1, Math.floor((i * totalFrames) / n));
    if (totalFrames >= 2 && i === n - 2 && idx === totalFrames - 1) {
      idx = totalFrames - 2;
    }
    if (totalFrames >= 2 && i === n - 1) {
      idx = totalFrames - 1;
    }
    chosen.push(sortedFrames[idx]);
  }
  return chosen;
}

function assignCleanScriptLinesPerScene(cleanLines: string[], sceneCount: number): string[] {
  const n = Math.max(1, sceneCount);
  const m = cleanLines.length;
  if (!m) return Array.from({ length: n }, () => "");

  if (m >= n) {
    return Array.from({ length: n }, (_, i) => {
      const start = Math.floor((i * m) / n);
      const end = Math.max(start + 1, Math.floor(((i + 1) * m) / n));
      // 한 장면당 최대 3문장까지만 묶어 가독성 유지 (마지막 장면은 끝 문장 포함)
      const slice = i === n - 1 ? cleanLines.slice(Math.max(start, end - 3), end) : cleanLines.slice(start, Math.min(end, start + 3));
      return cleanText(slice.join(" "));
    });
  }

  // 교정 문장 수(m)가 장면 수(n)보다 적은 경우: 첫·끝 장면을 포함해 균등하게 1:1 배정해 문장 중복 방지
  const results = Array.from({ length: n }, () => "");
  if (m === 1) {
    results[0] = cleanLines[0];
    return results;
  }

  let prevSlot = -1;
  for (let lineIdx = 0; lineIdx < m; lineIdx += 1) {
    const ideal = Math.round((lineIdx * (n - 1)) / (m - 1));
    const maxAllowed = n - (m - lineIdx);
    const slot = Math.min(maxAllowed, Math.max(prevSlot + 1, ideal));
    results[slot] = cleanLines[lineIdx];
    prevSlot = slot;
  }
  return results;
}

function assignTranscriptPerScene(
  sortedSegments: TranscriptSegment[],
  windows: Array<{ start: number; end: number; mid: number }>,
): string[] {
  const n = windows.length;
  if (!sortedSegments.length) return Array.from({ length: n }, () => "");

  const used = new Set<number>();
  const results: string[] = [];

  for (let i = 0; i < n; i += 1) {
    const win = windows[i];
    const span = Math.max(2, win.end - win.start);
    const lowerBound = i === 0 ? -Infinity : win.start;
    const upperBound = i === n - 1 ? Infinity : win.end;

    // 1순위: 현재 장면 시간 구간 [start, end] 안에 시작하는 미사용 대사
    let matchedIndices = sortedSegments
      .map((seg, idx) => ({ seg, idx }))
      .filter(({ seg, idx }) => !used.has(idx) && seg.start_sec >= lowerBound && seg.start_sec <= upperBound)
      .map(({ idx }) => idx);

    // 2순위: 경계 직전에 시작해 현재 구간까지 이어지는 미사용 대사 탐색
    if (!matchedIndices.length) {
      const lookBack = i === n - 1 ? Math.max(6, span * 1.2) : Math.max(2.5, span * 0.65);
      const lookAhead = Math.max(2, span * 0.35);
      matchedIndices = sortedSegments
        .map((seg, idx) => ({ seg, idx }))
        .filter(
          ({ seg, idx }) =>
            !used.has(idx) &&
            seg.start_sec >= win.start - lookBack &&
            seg.start_sec <= (i === n - 1 ? Infinity : win.end + lookAhead),
        )
        .sort(
          (a, b) =>
            Math.abs(sortedSegments[a.idx].start_sec - win.mid) -
            Math.abs(sortedSegments[b.idx].start_sec - win.mid),
        )
        .slice(0, 2)
        .map(({ idx }) => idx);
    }

    // 3순위: 마지막 장면이 비어 있으면 아직 남은 마지막 대사 또는 전체 마지막 대사 확보
    if (!matchedIndices.length && i === n - 1) {
      const remainingTail = sortedSegments
        .map((_, idx) => idx)
        .filter((idx) => !used.has(idx))
        .slice(-2);
      if (remainingTail.length) {
        matchedIndices = remainingTail;
      } else {
        matchedIndices = [sortedSegments.length - 1];
      }
    }

    // 4순위: 그 외 구간에서도 주변에 대사가 존재한다면 가장 가까운 세그먼트 1개 연결
    if (!matchedIndices.length) {
      const nearestUnused = sortedSegments
        .map((seg, idx) => ({ idx, dist: Math.abs(seg.start_sec - win.mid) }))
        .filter(({ idx, dist }) => !used.has(idx) && dist <= Math.max(12, span * 1.8))
        .sort((a, b) => a.dist - b.dist)[0];
      if (nearestUnused) {
        matchedIndices = [nearestUnused.idx];
      } else {
        const nearestAny = sortedSegments
          .map((seg, idx) => ({ idx, dist: Math.abs(seg.start_sec - win.mid) }))
          .filter(({ dist }) => dist <= Math.max(8, span * 1.2))
          .sort((a, b) => a.dist - b.dist)[0];
        if (nearestAny) {
          matchedIndices = [nearestAny.idx];
        }
      }
    }

    // 한 장면에 너무 길게 몰리지 않도록 최대 3세그먼트(마지막 구간에 남은 짧은 꼬리는 포함)
    const selected = matchedIndices.sort((a, b) => a - b).slice(0, 3);
    selected.forEach((idx) => used.add(idx));
    const joined = cleanText(selected.map((idx) => sortedSegments[idx].text).join(" "));
    results.push(joined);
  }

  return results;
}

function matchSectionForWindow(
  sections: SectionBreakdown[],
  win: { start: number; end: number; mid: number },
): SectionBreakdown | undefined {
  if (!sections.length) return undefined;

  let bestByOverlap: { section: SectionBreakdown; overlap: number } | undefined;
  for (const candidate of sections) {
    const overlap = Math.min(win.end, candidate.end_sec) - Math.max(win.start, candidate.start_sec);
    if (overlap > 0 && (!bestByOverlap || overlap > bestByOverlap.overlap)) {
      bestByOverlap = { section: candidate, overlap };
    }
  }
  if (bestByOverlap) return bestByOverlap.section;

  return sections.reduce<SectionBreakdown | undefined>((best, candidate) => {
    if (!best) return candidate;
    const candMid = (candidate.start_sec + candidate.end_sec) / 2;
    const bestMid = (best.start_sec + best.end_sec) / 2;
    return Math.abs(candMid - win.mid) < Math.abs(bestMid - win.mid) ? candidate : best;
  }, undefined);
}

function buildSceneTitle(
  section: SectionBreakdown | undefined,
  sceneIndex: number,
  totalScenes: number,
  subIndex: number,
  subTotal: number,
): string {
  const baseTitle = cleanText(section?.section_title) || (sceneIndex === 0 ? "초반 훅" : sceneIndex === totalScenes - 1 ? "결말 · 마무리" : "본론 전개");
  if (subTotal <= 1) return baseTitle;

  if (sceneIndex === 0) {
    return /훅|도입|오프닝/.test(baseTitle) ? `${baseTitle} (도입 1/${subTotal})` : `${baseTitle} · 초반 훅`;
  }
  if (sceneIndex === totalScenes - 1) {
    return /마무리|결말|엔딩|CTA/i.test(baseTitle) ? `${baseTitle} (최종 엔딩 · CTA)` : `${baseTitle} · 마무리 및 CTA`;
  }
  if (sceneIndex === totalScenes - 2 && subIndex === subTotal - 2) {
    return `${baseTitle} · 핵심 정리 직전`;
  }

  const progressionLabels = ["도입 전개", "핵심 포인트", "디테일 강조", "비교·검증", "전환 요약"];
  const label = progressionLabels[subIndex % progressionLabels.length];
  return `${baseTitle} · ${label} (${subIndex + 1}/${subTotal})`;
}

function buildOriginalAnalysis(params: {
  report: AnalysisReport;
  section?: SectionBreakdown;
  sceneIndex: number;
  totalScenes: number;
  subIndex: number;
  subTotal: number;
  win: { start: number; end: number };
  utterance: string;
}): string {
  const { report, section, sceneIndex, totalScenes, subIndex, subTotal, win, utterance } = params;
  const rangeLabel = `${clock(win.start)}–${clock(win.end)}`;
  const summary = cleanText(section?.narrative_summary);
  const editing = cleanText(section?.editing_style);
  const visual = cleanText(section?.visual_notes);
  const snippet = pickUtteranceSnippet(utterance, 44);
  const pattern = cleanText(report.editing_patterns[sceneIndex % Math.max(1, report.editing_patterns.length)]);
  const factor = cleanText(report.success_factors[sceneIndex % Math.max(1, report.success_factors.length)]);

  if (subTotal <= 1) {
    if (summary && editing && !summary.includes(editing)) {
      return `${summary} (${editing})`;
    }
    return summary || (snippet ? `${rangeLabel} 구간에서 "${snippet}" 내용을 중심으로 전개합니다.` : "원본 구간의 시각 흐름을 이어갑니다.");
  }

  // 첫 장면(오프닝 훅)
  if (sceneIndex === 0) {
    const hookText = cleanText(report.hook_analysis.summary);
    if (hookText && summary && hookText !== summary) {
      return `[초반 훅 · ${rangeLabel}] ${hookText}`;
    }
    return `[초반 훅 · ${rangeLabel}] ${summary || "시청자 시선을 붙잡는 도입 장면입니다."}`;
  }

  // 마지막 장면(최종 마무리/엔딩)
  if (sceneIndex === totalScenes - 1) {
    const parts: string[] = [];
    if (snippet) {
      parts.push(`[엔딩 · ${rangeLabel}] "${snippet}" 멘트로 영상을 마무리합니다.`);
    } else {
      parts.push(`[엔딩 · ${rangeLabel}] 영상의 최종 결론과 여운을 남기는 마무리 컷입니다.`);
    }
    if (editing) {
      parts.push(`편집 연출: ${editing}.`);
    } else if (factor) {
      parts.push(`마무리 포인트: ${factor}.`);
    }
    return parts.join(" ");
  }

  // 같은 섹션의 첫 번째 세부 장면
  if (subIndex === 0) {
    return `[${rangeLabel} 도입] ${summary || "섹션의 핵심 내용을 시작하는 구간입니다."}${snippet ? ` 핵심 대사: "${snippet}"` : ""}`;
  }

  // 마지막 직전 장면이 마지막 장면과 같은 섹션을 공유하는 경우 (빌드업/클라이맥스 강조)
  if (sceneIndex === totalScenes - 2) {
    const parts: string[] = [];
    if (snippet) {
      parts.push(`[${rangeLabel} 클라이맥스] "${snippet}" 흐름으로 결론 직전 핵심 근거를 강조합니다.`);
    } else {
      parts.push(`[${rangeLabel} 클라이맥스] 마무리 직전에 핵심 비교·포인트를 짚어주는 구간입니다.`);
    }
    if (visual) {
      parts.push(`시각 구성: ${visual}.`);
    } else if (pattern) {
      parts.push(`연출 특징: ${pattern}.`);
    }
    return parts.join(" ");
  }

  // 같은 섹션 내 중간 세부 장면들: 각 구간의 대사 + 편집/시각 포인트를 교차 배치해 중복 방지
  const detailVariants = [
    () =>
      `[${rangeLabel} 전개] ${snippet ? `"${snippet}" 내용을 전달하며` : "핵심 내용을 이어가며"} ${editing || visual || summary || "빠른 템포로 몰입감을 유지합니다."}`,
    () =>
      `[${rangeLabel} 디테일] ${visual ? `${visual} 화면을 중심으로` : "핵심 대상을 클로즈업하며"} ${snippet ? `"${snippet}" 포인트를 부각합니다.` : summary || "세부 특징을 설명합니다."}`,
    () =>
      `[${rangeLabel} 전환] ${snippet ? `"${snippet}" 멘트와 함께` : "장면 전환으로"} ${pattern || editing || factor || "시청자 이탈을 막고 다음 컷으로 연결합니다."}`,
  ];
  return detailVariants[(subIndex - 1) % detailVariants.length]();
}

function buildFilmingIdea(params: {
  section?: SectionBreakdown;
  sceneIndex: number;
  totalScenes: number;
  subIndex: number;
  subTotal: number;
  effectiveFormat: "shorts" | "longform";
  utterance: string;
}): string {
  const { section, sceneIndex, totalScenes, subIndex, subTotal, effectiveFormat, utterance } = params;
  const visual = cleanText(section?.visual_notes);
  const editing = cleanText(section?.editing_style);
  const isShorts = effectiveFormat === "shorts";
  const frameGuide = isShorts ? "세로 9:16 중앙 프레임" : "가로 16:9 3분할 구도";
  const snippet = pickUtteranceSnippet(utterance, 28);

  if (sceneIndex === 0) {
    return visual
      ? `${visual} 구도를 참고해 첫 2초 안에 핵심 대상·결론이 ${frameGuide}에 한눈에 들어오도록 클로즈업으로 시작합니다.`
      : `첫 2초 안에 핵심 대상과 궁금증을 ${frameGuide} 정면 클로즈업으로 바로 보여줘 이탈을 막습니다.`;
  }

  if (sceneIndex === totalScenes - 1) {
    const ctaTip = isShorts
      ? "마지막 1~2초는 루프 연결 또는 고정댓글·구독 유도 자막 여백을 하단에 남겨 마무리합니다."
      : "엔딩에서는 핵심 결론 한 줄 요약 카드와 댓글 질문·다음 영상 CTA를 정면 바스트 샷으로 정리합니다.";
    return editing
      ? `정면 바스트 샷 또는 완성 결과물 풀샷으로 전환하고(${editing} 리듬 참고), ${ctaTip}`
      : `정면 바스트 샷이나 최종 결과물 풀샷으로 안정감 있게 정리하며, ${ctaTip}`;
  }

  if (sceneIndex === totalScenes - 2 && subTotal > 1) {
    return visual
      ? `결론 직전 컷으로 ${visual} 요소를 타이트하게 비춘 뒤, 비교 결과나 리액션이 선명히 보이도록 카메라를 한 단계 당겨 촬영합니다.`
      : `엔딩 직전 설득력을 높이기 위해 핵심 비교 대상·사용 결과를 클로즈업에서 미디엄 샷으로 연결해 촬영합니다.`;
  }

  if (subTotal <= 1) {
    return visual
      ? `${visual} 구도를 참고해 ${frameGuide}에서 핵심 대상과 행동이 또렷하게 보이도록 촬영합니다.`
      : `${frameGuide}에서 핵심 대상과 행동이 잘 보이도록 정면 또는 클로즈업으로 촬영합니다.`;
  }

  const beatGuides = [
    () =>
      `${visual ? `${visual} 연출을 바탕으로 ` : ""}핵심 대상을 화면 중앙에 크게 잡는 디테일 클로즈업 인서트 컷으로 촬영합니다.`,
    () =>
      `${editing ? `${editing} 템포에 맞춰 ` : ""}시선 전환을 위해 측면 45도 또는 사용 동작이 드러나는 미디엄 샷으로 컷을 나눠 촬영합니다.`,
    () =>
      `${snippet ? `"${snippet}" 포인트에 맞춰 ` : ""}전·후 비교나 실제 사용 결과가 직관적으로 보이도록 손동작·오브젝트 중심 타이트 컷으로 구성합니다.`,
    () =>
      `${visual ? `${visual} 분위기를 유지하되 ` : ""}단조로움을 피하기 위해 앵글을 살짝 바꾼 리액션·보조 인서트 컷을 2~3초 간격으로 교차 배치합니다.`,
  ];

  return beatGuides[subIndex % beatGuides.length]();
}

function buildCaption(params: {
  utterance: string;
  sceneTitle: string;
  sceneIndex: number;
  totalScenes: number;
  previousCaption: string;
}): string {
  const { utterance, sceneTitle, sceneIndex, totalScenes, previousCaption } = params;
  const cleaned = cleanText(utterance);

  if (cleaned) {
    let text = truncateText(cleaned, 72);
    // 이전 장면과 자막이 동일하면 뒤쪽 구절을 우선 노출해 중복 방지
    if (text === previousCaption && cleaned.length > 24) {
      const half = Math.floor(cleaned.length / 2);
      const tail = cleanText(cleaned.slice(half));
      if (tail.length >= 6) {
        text = truncateText(tail, 72);
      }
    }
    if (sceneIndex === 0) return `훅 강조 자막: ${text}`;
    if (sceneIndex === totalScenes - 1) return `마무리 요약 자막: ${text}`;
    return `핵심 문장 자막: ${text}`;
  }

  if (sceneIndex === totalScenes - 1) {
    return `마무리 포인트 자막: ${sceneTitle} · 한 줄 결론 & 댓글 유도`;
  }
  return `시각 포인트 자막: ${sceneTitle}`;
}

export function buildStoryboardScenes({
  report,
  sourceDuration,
  appliedLength,
  sceneCount,
  effectiveFormat,
}: BuildStoryboardParams): BuiltStoryboardScene[] {
  const n = Math.max(1, sceneCount);
  if (!report.keyframes.length && !report.sections.length && !report.transcript_segments.length) {
    return [];
  }

  const sortedFrames = [...report.keyframes].sort((a, b) => a.timestamp_sec - b.timestamp_sec);
  const sortedSegments = [...report.transcript_segments].sort((a, b) => a.start_sec - b.start_sec);

  const inferredDuration = Math.max(
    sourceDuration || 0,
    report.sections[report.sections.length - 1]?.end_sec || 0,
    sortedFrames[sortedFrames.length - 1]?.timestamp_sec || 0,
    sortedSegments[sortedSegments.length - 1]?.start_sec || 0,
  );
  const effectiveDuration = inferredDuration > 0 ? inferredDuration : appliedLength;

  const windows = Array.from({ length: n }, (_, index) => {
    const start = (effectiveDuration * index) / n;
    const end = (effectiveDuration * (index + 1)) / n;
    return { start, end, mid: (start + end) / 2 };
  });

  const assignedFrames = chooseUniqueKeyframes(sortedFrames, windows, effectiveDuration);
  const cleanLines = (report.clean_script_lines || []).map((line) => cleanText(line)).filter(Boolean);
  const assignedUtterances = cleanLines.length
    ? assignCleanScriptLinesPerScene(cleanLines, n)
    : assignTranscriptPerScene(sortedSegments, windows);
  const matchedSections = windows.map((win) => matchSectionForWindow(report.sections, win));

  // 같은 SectionBreakdown에 매핑된 장면들의 그룹 크기 및 순번 계산
  const sectionCounts = new Map<SectionBreakdown, number>();
  matchedSections.forEach((sec) => {
    if (sec) sectionCounts.set(sec, (sectionCounts.get(sec) || 0) + 1);
  });
  const sectionSeen = new Map<SectionBreakdown, number>();

  const scenes: BuiltStoryboardScene[] = [];
  let prevCaption = "";

  for (let index = 0; index < n; index += 1) {
    const win = windows[index];
    const outputStart = (appliedLength * index) / n;
    const outputEnd = (appliedLength * (index + 1)) / n;
    const section = matchedSections[index];
    const keyframe = assignedFrames[index];
    const utterance = assignedUtterances[index] || "";

    const subIndex = section ? sectionSeen.get(section) || 0 : 0;
    const subTotal = section ? sectionCounts.get(section) || 1 : 1;
    if (section) sectionSeen.set(section, subIndex + 1);

    const sceneTitle = buildSceneTitle(section, index, n, subIndex, subTotal);
    const originalAnalysis = buildOriginalAnalysis({
      report,
      section,
      sceneIndex: index,
      totalScenes: n,
      subIndex,
      subTotal,
      win,
      utterance,
    });
    const filmingIdea = buildFilmingIdea({
      section,
      sceneIndex: index,
      totalScenes: n,
      subIndex,
      subTotal,
      effectiveFormat,
      utterance,
    });
    const narration = utterance
      ? utterance
      : index === n - 1
        ? "[시각 마무리 구간] 대사 대신 핵심 결과 화면과 자막·BGM으로 여운을 남기는 엔딩 구간입니다."
        : section?.narrative_summary
          ? `[시각 시연 · 전환 구간] ${cleanText(section.narrative_summary)}`
          : "[무대사·연출 구간] 별도 나레이션 없이 화면 전환과 자막으로 내용을 전달하는 구간입니다.";
    const caption = buildCaption({
      utterance,
      sceneTitle,
      sceneIndex: index,
      totalScenes: n,
      previousCaption: prevCaption,
    });
    prevCaption = caption;

    scenes.push({
      index,
      outputStart,
      outputEnd,
      sourceSec: win.start,
      sourceEndSec: win.end,
      section,
      keyframe,
      utterance,
      sceneTitle,
      originalAnalysis,
      filmingIdea,
      narration,
      caption,
    });
  }

  return scenes;
}
