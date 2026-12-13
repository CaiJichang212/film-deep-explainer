import React, { useMemo } from 'react';
import { Easing, Interactive, interpolate, useCurrentFrame } from 'remotion';
import { FONT_MONO, FONT_SANS, LAYOUT, PALETTE } from '../../theme';
import { getActTimeline, getBeatRange, phaseOpacity } from '../../timelineHelpers';
import { AnimatedCounter } from '../shared/AnimatedCounter';
import { CalloutRing } from '../shared/CalloutRing';
import { OrgChartTree, type OrgBranch } from '../shared/OrgChartTree';
import { SceneHeader } from '../shared/SceneHeader';
import { StampBadge } from '../shared/StampBadge';
import { StandaloneChrome } from '../shared/StandaloneChrome';

const Phase1HookQuestion: React.FC<{ readonly start: number; readonly end: number }> = ({
  start,
  end,
}) => {
  // All hooks MUST be called unconditionally before any early return.
  const frame = useCurrentFrame();
  const metricCards = useMemo(
    () => [
      {
        code: 'SIGNAL 01 // TIMELINE',
        title: '时间线与公开细节冲突',
        desc: '表层结论与原始画面时间坐标无法对齐，关键节点存在明显倒推缺口。',
        accent: PALETTE.crimsonBright,
        border: PALETTE.borderCrimson,
      },
      {
        code: 'SIGNAL 02 // MOTIVE',
        title: '关键人物行为动机异常',
        desc: '看似反常的临场决策，实则服务于更高层级的利益与制度约束。',
        accent: PALETTE.amber,
        border: PALETTE.borderWarm,
      },
    ],
    [],
  );

  const op = phaseOpacity(frame, start, end, true, false);
  if (op <= 0) return null;

  const ringProgress = interpolate(frame, [start + 24, start + 64], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        opacity: op,
        display: 'flex',
        gap: 32,
        alignItems: 'stretch',
      }}
    >
      {/* Left 55%: Core Contradiction Dossier Card */}
      <div
        style={{
          flex: 1.15,
          padding: '28px 34px',
          borderRadius: 14,
          backgroundColor: PALETTE.bgCard,
          border: `1.5px solid ${PALETTE.borderWarm}`,
          boxShadow: '0 22px 48px rgba(0, 0, 0, 0.48)',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          gap: 20,
        }}
      >
        <div>
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 18,
              fontWeight: 700,
              color: PALETTE.amber,
              letterSpacing: 1.4,
            }}
          >
            EVIDENCE AUDIT // 核心矛盾拆解
          </div>
          <div
            style={{
              fontFamily: FONT_SANS,
              fontSize: 40,
              fontWeight: 900,
              color: PALETTE.ink,
              marginTop: 12,
              lineHeight: 1.25,
            }}
          >
            表层定论看似严密，
            <span style={{ color: PALETTE.crimsonBright }}>但第一条证据就已自相矛盾</span>
          </div>
        </div>

        <div
          style={{
            padding: '24px 28px',
            borderRadius: 12,
            backgroundColor: PALETTE.bgCardAlt,
            border: `1px solid ${PALETTE.borderSubtle}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 24,
          }}
        >
          <div>
            <div style={{ fontFamily: FONT_MONO, fontSize: 17, color: PALETTE.cyan, fontWeight: 700 }}>
              VERIFIED CLUES // 可核验条目
            </div>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: 12, marginTop: 8 }}>
              <AnimatedCounter
                from={0}
                to={100}
                decimals={0}
                startFrame={start + 8}
                endFrame={start + 70}
                suffix="%"
                fontSize={82}
                color={PALETTE.amber}
              />
              <span style={{ fontFamily: FONT_SANS, fontSize: 28, fontWeight: 800, color: PALETTE.ink }}>
                原始记录对照
              </span>
            </div>
          </div>

          <CalloutRing
            width={220}
            height={68}
            label="KEY ANOMALY"
            color={PALETTE.crimsonBright}
            pillColor={PALETTE.amber}
            progress={ringProgress}
            fontSize={22}
          >
            <span
              style={{
                fontFamily: FONT_MONO,
                fontSize: 32,
                fontWeight: 900,
                color: PALETTE.ink,
              }}
            >
              CONTRADICTION
            </span>
          </CalloutRing>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 20 }}>
          <div style={{ fontFamily: FONT_SANS, fontSize: 24, color: PALETTE.inkSoft, lineHeight: 1.5 }}>
            以可验证的原片截图与公开文献为准，
            <strong style={{ color: PALETTE.ink }}>拒绝脑补与事后强行圆谎</strong>
          </div>
          <StampBadge
            label="结论存疑"
            sublabel="TIMELINE MISMATCH"
            enterFrame={start + 30}
            tiltDeg={-5}
            fontSize={34}
          />
        </div>
      </div>

      {/* Right 45%: Stacked Signal Cards */}
      <div
        style={{
          flex: 0.85,
          display: 'flex',
          flexDirection: 'column',
          gap: 20,
        }}
      >
        {metricCards.map((card, idx) => (
          <div
            key={card.code}
            style={{
              flex: 1,
              padding: '26px 30px',
              borderRadius: 14,
              backgroundColor: PALETTE.bgCard,
              border: `1.5px solid ${card.border}`,
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'center',
              gap: 12,
              translate: interpolate(
                frame,
                [start + idx * 18, start + idx * 18 + 22],
                ['36px 0px', '0px 0px'],
                {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                  easing: Easing.out(Easing.cubic),
                },
              ),
            }}
          >
            <div style={{ fontFamily: FONT_MONO, fontSize: 17, fontWeight: 700, color: card.accent }}>
              {card.code}
            </div>
            <div style={{ fontFamily: FONT_SANS, fontSize: 34, fontWeight: 900, color: PALETTE.ink, lineHeight: 1.2 }}>
              {card.title}
            </div>
            <div style={{ fontFamily: FONT_SANS, fontSize: 23, color: PALETTE.inkSoft, lineHeight: 1.48 }}>
              {card.desc}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

const Phase2InvestigationMap: React.FC<{ readonly start: number; readonly end: number }> = ({
  start,
  end,
}) => {
  // All hooks MUST be called unconditionally before any early return.
  const frame = useCurrentFrame();
  const branches: readonly OrgBranch[] = useMemo(
    () => [
      {
        code: 'THREAD 01 // MOTIVE',
        title: '人物与动机线',
        lines: ['逐帧细节对照', '拆解真实意图与利益链'],
        color: PALETTE.crimsonBright,
        tint: 'rgba(255, 92, 95, 0.11)',
      },
      {
        code: 'THREAD 02 // SYSTEM',
        title: '制度与背景线',
        lines: ['权威法规与史料', '还原真实时代运行机制'],
        color: PALETTE.cyan,
        tint: 'rgba(78, 168, 222, 0.11)',
      },
      {
        code: 'THREAD 03 // LOGIC',
        title: '数据与逻辑线',
        lines: ['跨章节交叉验证', '用硬数据锁定最终真相'],
        color: PALETTE.emerald,
        tint: 'rgba(52, 211, 153, 0.11)',
      },
    ],
    [],
  );

  const op = phaseOpacity(frame, start, end, false, true);
  if (op <= 0) return null;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        opacity: op,
        display: 'flex',
        flexDirection: 'column',
        gap: 20,
      }}
    >
      <div
        style={{
          fontFamily: FONT_SANS,
          fontSize: 40,
          fontWeight: 900,
          color: PALETTE.ink,
          textAlign: 'center',
          lineHeight: 1.2,
        }}
      >
        三条调查主线：从 <span style={{ color: PALETTE.amber }}>原始证据</span> 到{' '}
        <span style={{ color: PALETTE.crimsonBright }}>完整真相</span>
      </div>
      <OrgChartTree
        rootTitle="核心谜题：全案真实逻辑链"
        rootSubtitle="INVESTIGATION FRAMEWORK // 三维交叉印证"
        branches={branches}
        enterFrame={start + 6}
      />
    </div>
  );
};

const Act0Inner: React.FC<{ readonly standalone?: boolean; readonly actId?: string }> = ({
  standalone = false,
  actId = 'act0',
}) => {
  const { beats } = useMemo(() => getActTimeline(actId), [actId]);
  const [p1Start, p1End] = getBeatRange(beats, 'hook_core_question');
  const [p2Start, p2End] = getBeatRange(beats, 'hook_investigation_map');

  return (
    <>
      {standalone ? <StandaloneChrome actId={actId} layer="underlay" /> : null}
      <Interactive.Div
        name="Act0 Stage"
        style={{
          position: 'absolute',
          top: LAYOUT.stageTop,
          left: LAYOUT.stagePadX,
          right: LAYOUT.stagePadX,
          height: LAYOUT.stageHeight,
          display: 'flex',
          flexDirection: 'column',
        }}
      >
        <SceneHeader
          tag="ACT 01 // HOOK"
          title="开场悬念：一个被忽视的时间线矛盾"
          subtitle="原始证据对照 · 三条主线拆解完整真相"
          accentColor={PALETTE.crimsonBright}
        />
        <div style={{ position: 'relative', flex: 1 }}>
          <Phase1HookQuestion start={p1Start} end={p1End} />
          <Phase2InvestigationMap start={p2Start} end={p2End} />
        </div>
      </Interactive.Div>
      {standalone ? <StandaloneChrome actId={actId} layer="overlay" /> : null}
    </>
  );
};

export const Act0OpeningHook = Interactive.create({
  Component: Act0Inner,
  layout: 'absolute-fill',
  schema: {
    ...Interactive.backgroundSchema,
    standalone: { type: 'boolean', default: false, description: 'Standalone preview chrome' },
    actId: { type: 'string', default: 'act0', description: 'Timeline act identifier' },
  },
});
