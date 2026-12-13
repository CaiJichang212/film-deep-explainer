import React from 'react';
import { Easing, Img, interpolate, staticFile, useCurrentFrame } from 'remotion';
import type { WhitelistAsset } from '../../theme';

export type ScrimBackdropImgProps = {
  readonly asset: WhitelistAsset;
  readonly objectPosition?: string;
  readonly zoomFrom?: number;
  readonly zoomTo?: number;
  readonly motionFrames?: readonly [number, number];
  readonly opacity?: number;
};

/**
 * Full-bleed archival background image with numeric perceptual-scale motion
 * and a 3-stop vertical dark scrim for crisp foreground legibility.
 */
export const ScrimBackdropImg: React.FC<ScrimBackdropImgProps> = ({
  asset,
  objectPosition = 'center center',
  zoomFrom = 1.0,
  zoomTo = 1.07,
  motionFrames = [0, 180],
  opacity = 0.55,
}) => {
  const frame = useCurrentFrame();
  const safeStart = motionFrames[0];
  const safeEnd = Math.max(safeStart + 1, motionFrames[1]);

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        overflow: 'hidden',
        pointerEvents: 'none',
      }}
    >
      <Img
        src={staticFile(`assets/${asset}`)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          objectPosition,
          opacity,
          scale: interpolate(frame, [safeStart, safeEnd], [zoomFrom, zoomTo], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.cubic),
            output: 'perceptual-scale',
          }),
        }}
      />
      {/* 3-stop vertical gradient scrim */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(180deg, rgba(9, 12, 17, 0.78) 0%, rgba(12, 15, 20, 0.44) 48%, rgba(9, 12, 17, 0.90) 100%)',
        }}
      />
    </div>
  );
};
