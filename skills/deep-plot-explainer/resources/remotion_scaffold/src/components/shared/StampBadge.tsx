import React from 'react';
import { Easing, interpolate, useCurrentFrame } from 'remotion';
import { FONT_MONO, FONT_SANS, PALETTE } from '../../theme';

/**
 * Investigative archival stamp slam badge that settles cleanly within 10 frames.
 *
 * Timing rule: always keep `enterFrame <= phaseStart + 45` so the stamp has
 * already settled to `scale: 1` before mid-beat (~55%) QA frame captures.
 */
export const StampBadge: React.FC<{
  readonly label: string;
  readonly sublabel?: string;
  readonly color?: string;
  readonly enterFrame: number;
  readonly tiltDeg?: number;
  readonly fontSize?: number;
}> = ({
  label,
  sublabel,
  color = PALETTE.crimson,
  enterFrame,
  tiltDeg = -5,
  fontSize = 26,
}) => {
  const frame = useCurrentFrame();

  return (
    <div
      style={{
        display: 'inline-flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '10px 22px',
        borderRadius: 8,
        border: `3px solid ${color}`,
        outline: `2px solid ${color}`,
        outlineOffset: -7,
        backgroundColor: 'rgba(12, 15, 20, 0.88)',
        boxShadow: '0 12px 28px rgba(0, 0, 0, 0.45)',
        opacity: interpolate(frame, [enterFrame, enterFrame + 6], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        }),
        scale: interpolate(frame, [enterFrame, enterFrame + 10], [2.05, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.back(1.3)),
          output: 'perceptual-scale',
        }),
        rotate: `${tiltDeg}deg`,
      }}
    >
      <span
        style={{
          fontFamily: FONT_SANS,
          fontSize,
          fontWeight: 900,
          color,
          letterSpacing: 1.5,
          lineHeight: 1.15,
          whiteSpace: 'nowrap',
        }}
      >
        {label}
      </span>
      {sublabel ? (
        <span
          style={{
            marginTop: 3,
            fontFamily: FONT_MONO,
            fontSize: 13,
            fontWeight: 700,
            color: PALETTE.inkSoft,
            letterSpacing: 1.2,
            whiteSpace: 'nowrap',
          }}
        >
          {sublabel}
        </span>
      ) : null}
    </div>
  );
};
