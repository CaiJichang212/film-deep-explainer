import React from 'react';
import { Easing, Img, interpolate, staticFile, useCurrentFrame } from 'remotion';
import { FONT_MONO, FONT_SANS, PALETTE, type WhitelistAsset } from '../../theme';

export type EvidencePlateProps = {
  readonly asset: WhitelistAsset;
  readonly evidenceCode: string;
  readonly caption: string;
  readonly badgeColor?: string;
  readonly width: number;
  readonly height: number;
  readonly objectFit?: 'contain' | 'cover';
  readonly objectPosition?: string;
  readonly zoomFrom?: number;
  readonly zoomTo?: number;
  readonly panFrom?: string;
  readonly panTo?: string;
  readonly motionFrames?: readonly [number, number];
  readonly rotateDeg?: number;
  readonly children?: React.ReactNode;
};

export const EvidencePlate: React.FC<EvidencePlateProps> = ({
  asset,
  evidenceCode,
  caption,
  badgeColor = PALETTE.amber,
  width,
  height,
  objectFit = 'cover',
  objectPosition = 'center center',
  zoomFrom = 1,
  zoomTo = 1.04,
  panFrom = '0px 0px',
  panTo = '0px 0px',
  motionFrames = [0, 180],
  rotateDeg = 0,
  children,
}) => {
  const frame = useCurrentFrame();
  const headerH = 50;
  const innerW = width - 20;
  const innerH = height - headerH - 28;
  const safeStart = motionFrames[0];
  const safeEnd = Math.max(safeStart + 1, motionFrames[1]);

  return (
    <div
      style={{
        position: 'relative',
        width,
        height,
        borderRadius: 12,
        backgroundColor: '#131822',
        border: '1px solid rgba(244, 185, 66, 0.28)',
        boxShadow: '0 22px 48px rgba(0, 0, 0, 0.56)',
        padding: 10,
        boxSizing: 'border-box',
        rotate: `${rotateDeg}deg`,
      }}
    >
      {/* Translucent archival masking tape strips */}
      <div
        style={{
          position: 'absolute',
          top: -10,
          left: 26,
          width: 68,
          height: 22,
          backgroundColor: 'rgba(239, 231, 214, 0.24)',
          border: '1px solid rgba(239, 231, 214, 0.16)',
          rotate: '-6deg',
          pointerEvents: 'none',
        }}
      />
      <div
        style={{
          position: 'absolute',
          top: -10,
          right: 26,
          width: 68,
          height: 22,
          backgroundColor: 'rgba(239, 231, 214, 0.24)',
          border: '1px solid rgba(239, 231, 214, 0.16)',
          rotate: '5deg',
          pointerEvents: 'none',
        }}
      />

      {/* Header bar */}
      <div
        style={{
          height: headerH,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
          padding: '0 10px 8px 10px',
          boxSizing: 'border-box',
          borderBottom: '1px solid rgba(148, 163, 184, 0.16)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0, flex: 1 }}>
          <span
            style={{
              fontFamily: FONT_MONO,
              fontSize: 16,
              fontWeight: 800,
              letterSpacing: 1.2,
              color: PALETTE.bgBase,
              backgroundColor: badgeColor,
              padding: '4px 10px',
              borderRadius: 4,
              flexShrink: 0,
              whiteSpace: 'nowrap',
            }}
          >
            {evidenceCode}
          </span>
          <span
            style={{
              fontFamily: FONT_SANS,
              fontSize: 20,
              fontWeight: 700,
              color: PALETTE.ink,
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {caption}
          </span>
        </div>
        {width >= 860 ? (
          <span
            style={{
              fontFamily: FONT_MONO,
              fontSize: 13,
              color: PALETTE.inkSoft,
              flexShrink: 0,
              whiteSpace: 'nowrap',
            }}
          >
            ARCHIVE // VERIFIED
          </span>
        ) : null}
      </div>

      {/* Image viewport */}
      <div
        style={{
          position: 'relative',
          width: innerW,
          height: innerH,
          marginTop: 8,
          borderRadius: 8,
          overflow: 'hidden',
          backgroundColor: '#0A0D12',
        }}
      >
        <Img
          src={staticFile(`assets/${asset}`)}
          style={{
            width: '100%',
            height: '100%',
            objectFit,
            objectPosition,
            scale: interpolate(frame, [safeStart, safeEnd], [zoomFrom, zoomTo], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
              output: 'perceptual-scale',
            }),
            translate: interpolate(frame, [safeStart, safeEnd], [panFrom, panTo], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.out(Easing.cubic),
            }),
          }}
        />
        {children}
      </div>
    </div>
  );
};
