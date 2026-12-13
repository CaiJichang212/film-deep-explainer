import { type EasingFunction, interpolate } from 'remotion';
import {
  TIMELINE_ACTS,
  TIMELINE_BEATS,
  TIMELINE_CAPTIONS,
  type TimelineAct,
  type TimelineBeat,
  type TimelineCaption,
} from './data/timeline.generated';

export type LocalBeat = TimelineBeat & {
  readonly localStartFrame: number;
  readonly localEndFrame: number;
};

export const getActTimeline = (
  actId: string,
): {
  readonly act: TimelineAct;
  readonly beats: readonly LocalBeat[];
  readonly captions: readonly TimelineCaption[];
} => {
  const act = TIMELINE_ACTS.find((a) => a.act === actId) ?? TIMELINE_ACTS[0];
  const beats: LocalBeat[] = TIMELINE_BEATS.filter((b) => b.act === act.act).map((b) => ({
    ...b,
    localStartFrame: b.startFrame - act.startFrame,
    localEndFrame: b.endFrame - act.startFrame,
  }));
  const captions = TIMELINE_CAPTIONS.filter((c) => c.act === act.act);
  return { act, beats, captions };
};

export const getBeatRange = (
  beats: readonly LocalBeat[],
  fromCue: string,
  toCue?: string,
): readonly [number, number] => {
  const startBeat = beats.find((b) => b.visualCue === fromCue) ?? beats[0];
  const endBeat = toCue
    ? (beats.find((b) => b.visualCue === toCue) ?? beats[beats.length - 1])
    : startBeat;
  return [startBeat.localStartFrame, endBeat.localEndFrame];
};

export const phaseOpacity = (
  frame: number,
  startFrame: number,
  endFrame: number,
  isFirst = false,
  isLast = false,
): number => {
  const fade = 12;
  if (!isFirst && frame < startFrame) return 0;
  if (!isLast && frame >= endFrame) return 0;
  const fadeIn = isFirst ? 1 : Math.min(1, Math.max(0, (frame - startFrame) / fade));
  const fadeOut = isLast ? 1 : Math.min(1, Math.max(0, (endFrame - frame) / fade));
  return Math.min(fadeIn, fadeOut);
};

export const clampedInterpolate = (
  frame: number,
  inputRange: readonly [number, number],
  outputRange: readonly [number, number],
  easing?: EasingFunction,
): number =>
  interpolate(frame, inputRange, outputRange, {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    ...(easing ? { easing } : {}),
  });
