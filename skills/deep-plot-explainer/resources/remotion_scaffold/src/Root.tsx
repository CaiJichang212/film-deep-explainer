import React from 'react';
import { Composition, Folder, Still } from 'remotion';
import { ExplainerMaster } from './ExplainerMaster';
import { Act0OpeningHook } from './components/scenes/Act0OpeningHook';
import { CoverThumbnail } from './components/shared/CoverThumbnail';
import {
  TIMELINE_ACTS,
  TIMELINE_FPS,
  TOTAL_DURATION_FRAMES,
} from './data/timeline.generated';
import { LAYOUT } from './theme';

export type SceneComponentProps = {
  readonly standalone?: boolean;
  readonly actId?: string;
};

export const ACT_SCENE_COMPONENTS: Record<string, React.ComponentType<SceneComponentProps>> = {
  act0: Act0OpeningHook,
};

const toPascalCase = (value: string): string =>
  value
    .split(/[^A-Za-z0-9]+/)
    .filter(Boolean)
    .map((part) => part[0].toUpperCase() + part.slice(1))
    .join('');

export const RemotionRoot: React.FC = () => {
  if (TIMELINE_ACTS.length === 0) {
    throw new Error('TIMELINE_ACTS is empty; expected at least one act.');
  }

  return (
    <>
      <Composition
        id="ExplainerMaster"
        component={ExplainerMaster}
        durationInFrames={TOTAL_DURATION_FRAMES}
        fps={TIMELINE_FPS}
        width={LAYOUT.width}
        height={LAYOUT.height}
      />

      <Still
        id="CoverThumbnail"
        component={CoverThumbnail}
        width={1920}
        height={1080}
        defaultProps={{ variant: '16:9' as const }}
      />

      <Still
        id="CoverThumbnail4x3"
        component={CoverThumbnail}
        width={1600}
        height={1200}
        defaultProps={{ variant: '4:3' as const }}
      />

      <Folder name="Acts">
        {TIMELINE_ACTS.map((act) => {
          const SceneComponent = ACT_SCENE_COMPONENTS[act.act];
          if (!SceneComponent) {
            throw new Error(
              `Missing scene component for act "${act.act}" in ACT_SCENE_COMPONENTS.`,
            );
          }
          const compId = `${toPascalCase(act.act)}-Scene`;
          return (
            <Composition
              key={act.act}
              id={compId}
              component={SceneComponent}
              durationInFrames={act.durationFrames}
              fps={TIMELINE_FPS}
              width={LAYOUT.width}
              height={LAYOUT.height}
              defaultProps={{ standalone: true, actId: act.act }}
            />
          );
        })}
      </Folder>
    </>
  );
};
