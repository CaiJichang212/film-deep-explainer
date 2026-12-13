import React from 'react';
import { AbsoluteFill } from 'remotion';
import { FONT_MONO, LAYOUT, PALETTE } from '../../theme';

export const DossierBackdrop: React.FC<{
  readonly watermark?: string;
}> = ({ watermark = 'INVESTIGATIVE DOSSIER // ARCHIVE' }) => {
  return (
    <AbsoluteFill
      style={{
        backgroundColor: PALETTE.bgBase,
        overflow: 'hidden',
        pointerEvents: 'none',
      }}
    >
      {/* Subtle 48px archival blueprint grid */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          backgroundImage:
            'linear-gradient(to right, rgba(244, 185, 66, 0.035) 1px, transparent 1px), linear-gradient(to bottom, rgba(244, 185, 66, 0.035) 1px, transparent 1px)',
          backgroundSize: '48px 48px',
        }}
      />
      {/* Warm upper-left desk lamp glow + cold lower-right accent + edge vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse 68% 58% at 24% 22%, rgba(244, 185, 66, 0.08) 0%, rgba(12, 15, 20, 0) 68%), radial-gradient(ellipse 75% 70% at 82% 72%, rgba(78, 168, 222, 0.06) 0%, rgba(12, 15, 20, 0) 70%), radial-gradient(circle at 50% 48%, rgba(12, 15, 20, 0) 56%, rgba(4, 6, 9, 0.78) 100%)',
        }}
      />
      {/* Subtle bottom-left dossier watermark placed inside stage bounds, clear of SubtitleOverlay */}
      <div
        style={{
          position: 'absolute',
          top: LAYOUT.stageBottom - 24,
          left: LAYOUT.stagePadX,
          fontFamily: FONT_MONO,
          fontSize: 14,
          lineHeight: 1.2,
          letterSpacing: 2.2,
          color: 'rgba(182, 192, 206, 0.24)',
          textTransform: 'uppercase',
        }}
      >
        {watermark}
      </div>
    </AbsoluteFill>
  );
};
