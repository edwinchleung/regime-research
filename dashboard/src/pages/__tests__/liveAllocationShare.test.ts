import { describe, expect, it } from 'vitest';
import { calculateLiveAllocationShare, formatSimulationClock } from '@/pages/LiveSimulationPage';

describe('calculateLiveAllocationShare', () => {
  it('computes live allocation share from position market value and equity', () => {
    expect(calculateLiveAllocationShare(30000, 100000)).toBeCloseTo(0.3, 8);
    expect(calculateLiveAllocationShare(20000, 100000)).toBeCloseTo(0.2, 8);
  });

  it('returns zero for non-positive equity', () => {
    expect(calculateLiveAllocationShare(10000, 0)).toBe(0);
    expect(calculateLiveAllocationShare(10000, -100)).toBe(0);
  });
});

describe('formatSimulationClock', () => {
  it('formats replay timestamp in simulation clock without timezone shift', () => {
    expect(formatSimulationClock('2020-01-02T09:31:00Z')).toBe('09:31:00');
    expect(formatSimulationClock('2020-01-02T16:05:09+00:00')).toBe('16:05:09');
  });

  it('falls back to Date parsing for non-ISO strings', () => {
    expect(formatSimulationClock('not-a-timestamp')).toBe('not-a-timestamp');
  });
});
