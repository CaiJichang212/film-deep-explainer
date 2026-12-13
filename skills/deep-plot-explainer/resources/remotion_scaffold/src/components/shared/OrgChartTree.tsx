import React from 'react';
import { interpolate, useCurrentFrame } from 'remotion';
import { FONT_MONO, FONT_SANS, PALETTE } from '../../theme';

export type OrgBranch = {
  readonly code: string;
  readonly title: string;
  readonly lines: readonly string[];
  readonly color: string;
  readonly tint: string;
};

export type OrgChartTreeProps = {
  readonly topNode?: {
    readonly title: string;
    readonly subtitle?: string;
    readonly color?: string;
  };
  readonly rootTitle: string;
  readonly rootSubtitle: string;
  readonly branches: readonly OrgBranch[];
  readonly enterFrame?: number;
};

/**
 * Reusable 3-tier SVG orthogonal tree connector with color-coded child branch cards.
 * Supports optional `topNode` (Tier 1 -> Tier 2 root -> Tier 3 branches) or compact 2-tier layout.
 */
export const OrgChartTree: React.FC<OrgChartTreeProps> = ({
  topNode,
  rootTitle,
  rootSubtitle,
  branches,
  enterFrame = 0,
}) => {
  const frame = useCurrentFrame();
  const hasBranches = branches.length > 0;
  const branchCount = Math.max(1, branches.length);
  const svgW = 820;
  const xs = branches.map((_, i) =>
    branchCount === 1
      ? svgW / 2
      : 132 + (i * (svgW - 264)) / (branchCount - 1),
  );
  const minX = xs[0] ?? svgW / 2;
  const maxX = xs[xs.length - 1] ?? svgW / 2;

  const cardOpacity = interpolate(frame, [enterFrame, enterFrame + 16], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        flex: 1,
        padding: '18px 22px',
        borderRadius: 14,
        backgroundColor: PALETTE.bgCardAlt,
        border: `1px solid ${PALETTE.borderWarm}`,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        minHeight: 0,
        opacity: cardOpacity,
      }}
    >
      {topNode ? (
        <>
          <div
            style={{
              alignSelf: 'center',
              padding: '8px 22px',
              borderRadius: 10,
              backgroundColor: 'rgba(167, 139, 250, 0.14)',
              border: `1.5px solid ${topNode.color ?? PALETTE.violet}`,
              textAlign: 'center',
            }}
          >
            <div
              style={{
                fontFamily: FONT_SANS,
                fontSize: 21,
                fontWeight: 900,
                color: '#FFFFFF',
                lineHeight: 1.2,
              }}
            >
              {topNode.title}
            </div>
            {topNode.subtitle ? (
              <div
                style={{
                  fontFamily: FONT_SANS,
                  fontSize: 15,
                  fontWeight: 700,
                  color: topNode.color ?? PALETTE.violet,
                  marginTop: 2,
                }}
              >
                {topNode.subtitle}
              </div>
            ) : null}
          </div>
          <svg
            width="100%"
            height={22}
            viewBox={`0 0 ${svgW} 22`}
            style={{ display: 'block', flexShrink: 0 }}
          >
            <line
              x1={svgW / 2}
              y1={0}
              x2={svgW / 2}
              y2={22}
              stroke={topNode.color ?? PALETTE.violet}
              strokeWidth={2.5}
            />
          </svg>
        </>
      ) : null}

      {/* Root / Pivot Node */}
      <div
        style={{
          alignSelf: 'center',
          padding: '10px 28px',
          borderRadius: 12,
          background:
            'linear-gradient(135deg, rgba(224, 58, 62, 0.24) 0%, rgba(244, 185, 66, 0.16) 100%)',
          border: `1.5px solid ${PALETTE.amber}`,
          boxShadow: '0 8px 24px rgba(224, 58, 62, 0.18)',
          textAlign: 'center',
        }}
      >
        <div
          style={{
            fontFamily: FONT_SANS,
            fontSize: 24,
            fontWeight: 900,
            color: '#FFFFFF',
            lineHeight: 1.2,
          }}
        >
          {rootTitle}
        </div>
        <div
          style={{
            fontFamily: FONT_SANS,
            fontSize: 17,
            fontWeight: 700,
            color: PALETTE.amber,
            marginTop: 4,
          }}
        >
          {rootSubtitle}
        </div>
      </div>

      {hasBranches ? (
        <>
          {/* SVG Orthogonal Tree Connector */}
          <svg
            width="100%"
            height={44}
            viewBox={`0 0 ${svgW} 44`}
            style={{ display: 'block', flexShrink: 0 }}
          >
            <line x1={svgW / 2} y1={0} x2={svgW / 2} y2={20} stroke={PALETTE.amber} strokeWidth={2.5} />
            {branchCount > 1 ? (
              <line
                x1={minX}
                y1={20}
                x2={maxX}
                y2={20}
                stroke="rgba(244, 185, 66, 0.72)"
                strokeWidth={2.5}
              />
            ) : null}
            {branches.map((branch, idx) => {
              const x = xs[idx];
              return (
                <g key={branch.code}>
                  <line x1={x} y1={20} x2={x} y2={38} stroke={branch.color} strokeWidth={2.5} />
                  <circle cx={x} cy={38} r={6} fill={branch.color} fillOpacity={0.28} />
                  <circle cx={x} cy={38} r={3.5} fill={branch.color} />
                </g>
              );
            })}
          </svg>

          {/* Color-Coded Child Branch Cards */}
          <div style={{ flex: 1, display: 'flex', gap: 14, minHeight: 0 }}>
            {branches.map((branch) => (
              <div
                key={branch.code}
                style={{
                  flex: 1,
                  padding: '14px 14px',
                  borderRadius: 10,
                  backgroundColor: branch.tint,
                  borderTop: `4px solid ${branch.color}`,
                  borderLeft: `1px solid ${PALETTE.borderSubtle}`,
                  borderRight: `1px solid ${PALETTE.borderSubtle}`,
                  borderBottom: `1px solid ${PALETTE.borderSubtle}`,
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'center',
                  alignItems: 'center',
                  textAlign: 'center',
                  gap: 6,
                }}
              >
                <div
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 14,
                    fontWeight: 800,
                    color: branch.color,
                    letterSpacing: 1.2,
                  }}
                >
                  {branch.code}
                </div>
                <div
                  style={{
                    fontFamily: FONT_SANS,
                    fontSize: 26,
                    fontWeight: 900,
                    color: '#FFFFFF',
                    lineHeight: 1.2,
                  }}
                >
                  {branch.title}
                </div>
                <div
                  style={{
                    fontFamily: FONT_SANS,
                    fontSize: 19,
                    color: PALETTE.inkSoft,
                    lineHeight: 1.38,
                  }}
                >
                  {branch.lines.map((line, i) => (
                    <React.Fragment key={line}>
                      {i > 0 && <br />}
                      {line}
                    </React.Fragment>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </>
      ) : null}
    </div>
  );
};
