import React from 'react';
import { Easing, interpolate, useCurrentFrame } from 'remotion';
import { FONT_MONO, PALETTE } from '../../theme';

export const AnimatedCounter: React.FC<{
  readonly from?: number;
  readonly to: number;
  readonly startFrame: number;
  readonly endFrame: number;
  readonly decimals?: number;
  readonly prefix?: string;
  readonly suffix?: string;
  readonly fontSize?: number;
  readonly color?: string;
  readonly fontFamily?: string;
}> = ({
  from = 0,
  to,
  startFrame,
  endFrame,
  decimals = 1,
  prefix = '',
  suffix = '',
  fontSize = 64,
  color = PALETTE.amber,
  fontFamily = FONT_MONO,
}) => {
  const frame = useCurrentFrame();
  const safeEnd = Math.max(startFrame + 1, endFrame);
  const value = interpolate(frame, [startFrame, safeEnd], [from, to], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <span
      style={{
        fontFamily,
        fontSize,
        fontWeight: 800,
        color,
        fontVariantNumeric: 'tabular-nums',
        letterSpacing: -0.5,
        lineHeight: 1.05,
      }}
    >
      {prefix}
      {value.toFixed(decimals)}
      {suffix}
    </span>
  );
};
