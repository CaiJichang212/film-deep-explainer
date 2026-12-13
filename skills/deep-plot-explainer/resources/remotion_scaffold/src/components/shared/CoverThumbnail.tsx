import React from 'react';
import { Highlight } from '@remotion/rough-notation';
import { AbsoluteFill, Img, staticFile } from 'remotion';
import { FONT_MONO, FONT_SANS, PALETTE, type WhitelistAsset } from '../../theme';
import { CalloutRing } from './CalloutRing';

export type CoverThumbnailProps = {
  readonly variant?: '16:9' | '4:3';
  readonly workTitle?: string;
  readonly headlinePrefix?: string;
  readonly highlightToken?: string;
  readonly headlineBottom?: string;
  readonly calloutTop?: string;
  readonly calloutBottom?: string;
  readonly leftAsset?: WhitelistAsset;
  readonly rightAsset?: WhitelistAsset;
  readonly leftCalloutLabel?: string;
};

export const CoverThumbnail: React.FC<CoverThumbnailProps> = ({
  variant = '16:9',
  workTitle = '深度拉片解析',
  headlinePrefix = '关键',
  highlightToken = '线索',
  headlineBottom = '真相是谁？',
  calloutTop = '关键证据',
  calloutBottom = '时间线反转',
  leftAsset,
  rightAsset,
  leftCalloutLabel = 'EVIDENCE // 01',
}) => {
  const is4x3 = variant === '4:3';

  const leftPanelWidth = is4x3 ? 1000 : 1160;
  const rightPanelWidth = is4x3 ? 860 : 1120;
  const seamBridge = is4x3 ? { left: 810, width: 250 } : { left: 790, width: 400 };

  const leftMask = is4x3
    ? 'linear-gradient(90deg, #000 0%, #000 76%, rgba(0,0,0,0.45) 89%, transparent 99%)'
    : 'linear-gradient(90deg, #000 0%, #000 70%, rgba(0,0,0,0.45) 84%, transparent 98%)';

  const rightMask = is4x3
    ? 'linear-gradient(90deg, transparent 0%, rgba(0,0,0,0.35) 22%, #000 44%, #000 100%)'
    : 'linear-gradient(90deg, transparent 0%, rgba(0,0,0,0.35) 16%, #000 38%, #000 100%)';

  const seamMask =
    'linear-gradient(90deg, transparent 0%, #000 35%, #000 65%, transparent 100%)';

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#090C11',
        overflow: 'hidden',
        fontFamily: FONT_SANS,
      }}
    >
      {/* Left: Evidence close-up panel with smooth right-edge alpha mask */}
      <div
        style={{
          position: 'absolute',
          left: 0,
          top: 0,
          bottom: 0,
          width: leftPanelWidth,
          overflow: 'hidden',
          opacity: 0.96,
          maskImage: leftMask,
          WebkitMaskImage: leftMask,
        }}
      >
        {leftAsset ? (
          <Img
            src={staticFile(`assets/${leftAsset}`)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: 'center center',
              rotate: '-2deg',
              scale: 1.06,
            }}
          />
        ) : (
          <div
            style={{
              width: '100%',
              height: '100%',
              background:
                'radial-gradient(circle at 36% 36%, rgba(244, 185, 66, 0.16) 0%, #121824 55%, #090C11 100%)',
              backgroundImage:
                'linear-gradient(to right, rgba(244, 185, 66, 0.06) 1px, transparent 1px), linear-gradient(to bottom, rgba(244, 185, 66, 0.06) 1px, transparent 1px)',
              backgroundSize: '44px 44px',
            }}
          />
        )}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              'linear-gradient(180deg, rgba(9,12,17,0.18) 0%, rgba(9,12,17,0) 24%, rgba(9,12,17,0) 78%, rgba(9,12,17,0.48) 100%)',
          }}
        />
      </div>

      {/* Right: Moody portrait / keyframe panel with smooth left-edge alpha mask */}
      <div
        style={{
          position: 'absolute',
          right: 0,
          top: 0,
          bottom: 0,
          width: rightPanelWidth,
          overflow: 'hidden',
          maskImage: rightMask,
          WebkitMaskImage: rightMask,
        }}
      >
        {rightAsset ? (
          <Img
            src={staticFile(`assets/${rightAsset}`)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: 'center top',
              scale: 1.04,
            }}
          />
        ) : (
          <div
            style={{
              width: '100%',
              height: '100%',
              background:
                'radial-gradient(circle at 68% 35%, rgba(224, 58, 62, 0.22) 0%, #141822 52%, #090C11 100%)',
            }}
          />
        )}
        {/* Dark-crimson suspense vignette */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              'linear-gradient(90deg, rgba(9,12,17,0.22) 0%, rgba(28,8,14,0.24) 54%, rgba(9,12,17,0.60) 100%)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              'linear-gradient(180deg, rgba(9,12,17,0.42) 0%, rgba(24,8,12,0.14) 45%, rgba(9,12,17,0.72) 100%)',
          }}
        />
      </div>

      {/* Feathered horizontal seam bridge */}
      <div
        style={{
          position: 'absolute',
          left: seamBridge.left,
          width: seamBridge.width,
          top: 0,
          bottom: 0,
          backdropFilter: 'blur(6px)',
          WebkitBackdropFilter: 'blur(6px)',
          maskImage: seamMask,
          WebkitMaskImage: seamMask,
          pointerEvents: 'none',
        }}
      />

      {/* Decoupled rough-notation evidence highlight */}
      <div
        style={{
          position: 'absolute',
          left: is4x3 ? 136 : 190,
          top: is4x3 ? 150 : 140,
        }}
      >
        <CalloutRing
          width={184}
          height={62}
          label={leftCalloutLabel}
          color={PALETTE.crimsonBright}
          pillColor={PALETTE.amber}
          fontSize={is4x3 ? 30 : 32}
        >
          <span
            style={{
              fontFamily: FONT_MONO,
              fontSize: 26,
              fontWeight: 900,
              color: PALETTE.ink,
              letterSpacing: 1.2,
            }}
          >
            TIMELINE
          </span>
        </CalloutRing>
      </div>

      {/* Bottom-left soft dark backing for explosive crimson callout */}
      <div
        style={{
          position: 'absolute',
          left: 0,
          bottom: 0,
          width: is4x3 ? 780 : 880,
          height: is4x3 ? 470 : 450,
          background:
            'radial-gradient(ellipse at 24% 84%, rgba(9, 12, 17, 0.86) 0%, rgba(9, 12, 17, 0.56) 44%, rgba(9, 12, 17, 0) 76%)',
          pointerEvents: 'none',
        }}
      />

      {/* Bottom-left explosive crimson-red callout block */}
      <div
        style={{
          position: 'absolute',
          left: is4x3 ? 48 : 64,
          bottom: is4x3 ? 64 : 58,
          rotate: '-3deg',
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            fontFamily: FONT_SANS,
            fontSize: is4x3 ? 112 : 122,
            fontWeight: 900,
            color: '#FF2429',
            WebkitTextStroke: '3.5px #FFF4DC',
            paintOrder: 'stroke fill',
            textShadow: '0 0 28px rgba(255, 36, 41, 0.78), 0 10px 24px rgba(0, 0, 0, 0.96)',
            lineHeight: 1.04,
            whiteSpace: 'nowrap',
          }}
        >
          {calloutTop}
        </div>
        <div
          style={{
            fontFamily: FONT_SANS,
            fontSize: is4x3 ? 92 : 100,
            fontWeight: 900,
            color: '#FF3338',
            WebkitTextStroke: '3px #FFF4DC',
            paintOrder: 'stroke fill',
            textShadow: '0 0 28px rgba(255, 36, 41, 0.78), 0 10px 24px rgba(0, 0, 0, 0.96)',
            letterSpacing: 4,
            marginTop: 6,
            lineHeight: 1.08,
            whiteSpace: 'nowrap',
          }}
        >
          {calloutBottom}
        </div>
      </div>

      {/* Right Foreground Typography with 130px 4:3 duration badge clearance */}
      <div
        style={{
          position: 'absolute',
          right: 0,
          top: 0,
          bottom: 0,
          width: is4x3 ? 710 : 880,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'flex-start',
          padding: is4x3 ? '40px 44px 130px 88px' : '50px 72px 70px 92px',
          boxSizing: 'border-box',
        }}
      >
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            padding: '8px 20px',
            borderRadius: 8,
            backgroundColor: 'rgba(224, 58, 62, 0.28)',
            border: '1.5px solid rgba(255, 92, 95, 0.72)',
            marginBottom: is4x3 ? 28 : 30,
          }}
        >
          <span
            style={{
              fontFamily: FONT_SANS,
              fontSize: 40,
              fontWeight: 800,
              color: '#FFD4D4',
              letterSpacing: 1.5,
            }}
          >
            {workTitle}
          </span>
        </div>

        <div
          style={{
            fontSize: is4x3 ? 112 : 122,
            fontWeight: 900,
            color: '#FFFFFF',
            lineHeight: 1.15,
            letterSpacing: -1,
            textShadow: '0 10px 32px rgba(0,0,0,0.92), 0 2px 10px rgba(0,0,0,0.85)',
          }}
        >
          {headlinePrefix}{' '}
          <Highlight color="rgba(224, 58, 62, 0.90)" progress={1}>
            <span style={{ color: PALETTE.amber, padding: '0 16px' }}>{highlightToken}</span>
          </Highlight>
          <br />
          {headlineBottom}
        </div>
      </div>
    </AbsoluteFill>
  );
};
