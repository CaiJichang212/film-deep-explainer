import React, { useMemo } from 'react';
import { useCurrentFrame, useVideoConfig } from 'remotion';
import type { TimelineBeat, TimelineCaption } from '../../data/timeline.generated';
import { FONT_SANS, LAYOUT, PALETTE } from '../../theme';

type HighlightSegment = {
  readonly text: string;
  readonly tone: 'normal' | 'amber' | 'crimson';
};

const DEFAULT_ALERT_KEYWORDS = [
  '拆穿',
  '矛盾',
  '站不住脚',
  '暴跌',
  '反转',
  '伪证',
  '陷阱',
] as const;

const NUMERIC_TOKEN_PATTERN =
  '\\d+(?:\\.\\d+)?(?:万亿|亿美元|万美元|亿元|亿|万元|万|%|公斤|千克|倍|年|月|日|天|小时|分钟|元|条|页|次)?|第\\d+[条页行幕季集]';

const compileSegments = (
  text: string,
  highlightTerms: readonly string[],
  alertSet: ReadonlySet<string>,
): readonly HighlightSegment[] => {
  const escapedTerms = highlightTerms
    .filter((t) => t.length > 0)
    .sort((a, b) => b.length - a.length)
    .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));

  const patternSource = escapedTerms.length
    ? `(${escapedTerms.join('|')}|${NUMERIC_TOKEN_PATTERN})`
    : `(${NUMERIC_TOKEN_PATTERN})`;
  const regex = new RegExp(patternSource, 'g');

  const segments: HighlightSegment[] = [];
  let lastIdx = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      segments.push({ text: text.slice(lastIdx, match.index), tone: 'normal' });
    }
    const token = match[0];
    let isCrimson = alertSet.has(token);
    if (!isCrimson) {
      for (const kw of alertSet) {
        if (token.includes(kw)) {
          isCrimson = true;
          break;
        }
      }
    }
    segments.push({
      text: token,
      tone: isCrimson ? 'crimson' : 'amber',
    });
    lastIdx = match.index + token.length;
  }

  if (lastIdx < text.length) {
    segments.push({ text: text.slice(lastIdx), tone: 'normal' });
  }
  return segments;
};

const captionCacheKey = (c: TimelineCaption): string => `${c.beatId}:${c.startMs}`;

const findActiveCaption = (
  sortedCaptions: readonly TimelineCaption[],
  currentMs: number,
): TimelineCaption | undefined => {
  let lo = 0;
  let hi = sortedCaptions.length - 1;
  let candidateIdx = -1;

  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    if (sortedCaptions[mid].startMs <= currentMs) {
      candidateIdx = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }

  if (candidateIdx < 0) {
    return undefined;
  }

  const candidate = sortedCaptions[candidateIdx];
  if (currentMs < candidate.endMs) {
    return candidate;
  }
  for (let i = candidateIdx - 1; i >= 0 && sortedCaptions[i].startMs === candidate.startMs; i--) {
    if (currentMs < sortedCaptions[i].endMs) {
      return sortedCaptions[i];
    }
  }
  return undefined;
};

export const SubtitleOverlay: React.FC<{
  readonly captions: readonly TimelineCaption[];
  readonly beats: readonly TimelineBeat[];
  readonly msOffset?: number;
  readonly alertKeywords?: readonly string[];
}> = ({ captions, beats, msOffset = 0, alertKeywords = DEFAULT_ALERT_KEYWORDS }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const alertKeywordsKey = alertKeywords.join('\0');

  const { sortedCaptions, precompiledMap } = useMemo(() => {
    const beatById = new Map<string, TimelineBeat>();
    for (const beat of beats) {
      beatById.set(beat.id, beat);
    }
    const alertSet = new Set(alertKeywordsKey ? alertKeywordsKey.split('\0') : []);
    const sorted = [...captions].sort((a, b) => a.startMs - b.startMs);
    const map = new Map<string, readonly HighlightSegment[]>();
    for (const caption of sorted) {
      const beat = beatById.get(caption.beatId);
      const terms = beat?.highlightTerms ?? [];
      map.set(captionCacheKey(caption), compileSegments(caption.text, terms, alertSet));
    }
    return { sortedCaptions: sorted, precompiledMap: map };
  }, [captions, beats, alertKeywordsKey]);

  const currentMs = (frame / fps) * 1000 + msOffset;
  const activeCaption = findActiveCaption(sortedCaptions, currentMs);
  if (!activeCaption) {
    return null;
  }

  const segments = precompiledMap.get(captionCacheKey(activeCaption)) ?? [
    { text: activeCaption.text, tone: 'normal' as const },
  ];

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: 0,
        height: LAYOUT.subtitleZoneHeight,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '0 64px 12px 64px',
        boxSizing: 'border-box',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          maxWidth: 1620,
          backgroundColor: 'rgba(8, 11, 16, 0.94)',
          border: '1.5px solid rgba(244, 185, 66, 0.42)',
          borderRadius: 14,
          padding: '14px 38px',
          boxSizing: 'border-box',
          boxShadow: '0 10px 30px rgba(0, 0, 0, 0.72)',
          textAlign: 'center',
          overflow: 'hidden',
        }}
      >
        <span
          style={{
            display: 'block',
            fontFamily: FONT_SANS,
            fontSize: 44,
            fontWeight: 700,
            lineHeight: 1.28,
            letterSpacing: 0.6,
            color: '#FFFFFF',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
          }}
        >
          {segments.map((seg, idx) =>
            seg.tone === 'normal' ? (
              <React.Fragment key={idx}>{seg.text}</React.Fragment>
            ) : (
              <span
                key={idx}
                style={{
                  color: seg.tone === 'crimson' ? PALETTE.crimsonBright : PALETTE.amber,
                  fontWeight: 900,
                }}
              >
                {seg.text}
              </span>
            ),
          )}
        </span>
      </div>
    </div>
  );
};
