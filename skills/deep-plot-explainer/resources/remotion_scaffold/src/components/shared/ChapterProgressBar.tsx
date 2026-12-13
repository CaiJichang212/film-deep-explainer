import React from 'react';
import { useCurrentFrame } from 'remotion';
import { TIMELINE_ACTS } from '../../data/timeline.generated';
import { FONT_MONO, FONT_SANS, LAYOUT, PALETTE } from '../../theme';

export const ChapterProgressBar: React.FC<{
  readonly frameOffset?: number;
}> = ({ frameOffset = 0 }) => {
  const localFrame = useCurrentFrame();
  const globalFrame = localFrame + frameOffset;

  return (
    <div
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        right: 0,
        height: LAYOUT.topBarHeight,
        padding: `10px ${LAYOUT.stagePadX}px 8px ${LAYOUT.stagePadX}px`,
        boxSizing: 'border-box',
        display: 'flex',
        alignItems: 'center',
        gap: 10,
        background:
          'linear-gradient(180deg, rgba(10, 13, 18, 0.96) 0%, rgba(10, 13, 18, 0.88) 82%, rgba(10, 13, 18, 0.72) 100%)',
        borderBottom: '1px solid rgba(244, 185, 66, 0.24)',
        pointerEvents: 'none',
      }}
    >
      {TIMELINE_ACTS.map((act, idx) => {
        const isActive = globalFrame >= act.startFrame && globalFrame < act.endFrame;
        const isDone = globalFrame >= act.endFrame;
        const pct = isDone
          ? 100
          : isActive
            ? Math.min(
                100,
                Math.max(
                  0,
                  ((globalFrame - act.startFrame) / Math.max(1, act.durationFrames)) * 100,
                ),
              )
            : 0;

        return (
          <div
            key={act.act}
            style={{
              flex: 1,
              minWidth: 0,
              display: 'flex',
              flexDirection: 'column',
              gap: 6,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
              <span
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 16,
                  fontWeight: 800,
                  color: isActive ? PALETTE.amber : isDone ? '#DCE4EE' : '#9AA7B8',
                  flexShrink: 0,
                }}
              >
                {String(idx + 1).padStart(2, '0')}
              </span>
              <span
                style={{
                  fontFamily: FONT_SANS,
                  fontSize: 19,
                  fontWeight: isActive ? 800 : 700,
                  color: isActive ? '#FFFFFF' : isDone ? '#DCE4EE' : '#9AA7B8',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                }}
              >
                {act.title}
              </span>
            </div>
            <div
              style={{
                height: 6,
                borderRadius: 3,
                backgroundColor: 'rgba(148, 163, 184, 0.24)',
                overflow: 'hidden',
              }}
            >
              <div
                style={{
                  width: `${pct.toFixed(1)}%`,
                  height: '100%',
                  backgroundColor: isActive
                    ? PALETTE.crimsonBright
                    : isDone
                      ? PALETTE.amber
                      : 'transparent',
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
};
