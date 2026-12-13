import React from 'react';
import { Easing, interpolate, useCurrentFrame } from 'remotion';
import { FONT_MONO, FONT_SANS, PALETTE } from '../../theme';

export const SceneHeader: React.FC<{
  readonly tag: string;
  readonly title: string;
  readonly subtitle: string;
  readonly accentColor?: string;
}> = ({ tag, title, subtitle, accentColor = PALETTE.amber }) => {
  const frame = useCurrentFrame();

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 24,
        borderBottom: '1px solid rgba(148, 163, 184, 0.2)',
        paddingBottom: 12,
        marginBottom: 16,
        opacity: interpolate(frame, [0, 14], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        }),
        translate: interpolate(frame, [0, 16], ['0px -12px', '0px 0px'], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        }),
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, minWidth: 0, flex: 1 }}>
        <span
          style={{
            fontFamily: FONT_MONO,
            fontSize: 17,
            fontWeight: 800,
            letterSpacing: 1.4,
            color: PALETTE.bgBase,
            backgroundColor: accentColor,
            padding: '6px 14px',
            borderRadius: 6,
            whiteSpace: 'nowrap',
            flexShrink: 0,
          }}
        >
          {tag}
        </span>
        <span
          style={{
            fontFamily: FONT_SANS,
            fontSize: 35,
            fontWeight: 900,
            color: '#FFFFFF',
            letterSpacing: 0.3,
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
          }}
        >
          {title}
        </span>
      </div>
      <span
        style={{
          fontFamily: FONT_SANS,
          fontSize: 20,
          fontWeight: 700,
          color: '#D5DEE9',
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          maxWidth: 680,
          flexShrink: 0,
        }}
      >
        {subtitle}
      </span>
    </div>
  );
};
