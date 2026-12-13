import React from 'react';
import { Circle } from '@remotion/rough-notation';
import { FONT_MONO, PALETTE } from '../../theme';

export type CalloutRingProps = {
  readonly width: number;
  readonly height: number;
  readonly label?: string;
  readonly color?: string;
  readonly pillColor?: string;
  readonly pillBorderColor?: string;
  readonly strokeWidth?: number;
  readonly progress?: number;
  readonly fontSize?: number;
  readonly placement?: 'bottom' | 'top';
  readonly children?: React.ReactNode;
};

/**
 * Decoupled rough-notation Circle anchor: wraps a fixed-size target box so
 * the label pill never stretches the hand-drawn ellipse bounds.
 */
export const CalloutRing: React.FC<CalloutRingProps> = ({
  width,
  height,
  label,
  color = PALETTE.crimsonBright,
  pillColor = PALETTE.amber,
  pillBorderColor = 'rgba(244, 185, 66, 0.78)',
  strokeWidth = 5,
  progress = 1,
  fontSize = 26,
  placement = 'bottom',
  children,
}) => {
  const pillStyle: React.CSSProperties =
    placement === 'top'
      ? {
          position: 'absolute',
          bottom: '100%',
          left: '50%',
          translate: '-50% -10px',
        }
      : {
          position: 'absolute',
          top: '100%',
          left: '50%',
          translate: '-50% 10px',
        };

  return (
    <div style={{ position: 'relative', display: 'inline-block' }}>
      <Circle
        color={color}
        strokeWidth={strokeWidth}
        progress={progress}
        padding={{ top: 6, right: 10, bottom: 6, left: 10 }}
      >
        <div
          style={{
            width,
            height,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          {children}
        </div>
      </Circle>
      {label ? (
        <span
          style={{
            ...pillStyle,
            whiteSpace: 'nowrap',
            padding: '5px 14px',
            borderRadius: 6,
            backgroundColor: 'rgba(9, 12, 17, 0.92)',
            border: `1.5px solid ${pillBorderColor}`,
            fontFamily: FONT_MONO,
            fontSize,
            fontWeight: 900,
            color: pillColor,
            letterSpacing: 0.6,
            boxShadow: '0 8px 20px rgba(0, 0, 0, 0.65)',
            pointerEvents: 'none',
          }}
        >
          {label}
        </span>
      ) : null}
    </div>
  );
};
