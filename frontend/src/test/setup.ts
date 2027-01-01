import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// jsdom does not implement scrollTo, matchMedia, object URLs, or media playback.
if (typeof window !== 'undefined') {
  window.scrollTo = vi.fn();
  if (!window.matchMedia) {
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
  }
  if (!URL.createObjectURL) URL.createObjectURL = vi.fn(() => 'blob:mock-preview');
  if (!URL.revokeObjectURL) URL.revokeObjectURL = vi.fn();

  const mediaTimes = new WeakMap<HTMLMediaElement, number>();
  Object.defineProperty(HTMLMediaElement.prototype, 'currentTime', {
    configurable: true,
    get(this: HTMLMediaElement) {
      return mediaTimes.get(this) ?? 0;
    },
    set(this: HTMLMediaElement, value: number) {
      mediaTimes.set(this, Number(value));
    },
  });
  HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
  HTMLMediaElement.prototype.pause = vi.fn();
  HTMLMediaElement.prototype.load = vi.fn();
}
