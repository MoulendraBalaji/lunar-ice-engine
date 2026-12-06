import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Header from '../components/Header';
import TelemetryHUD from '../components/TelemetryHUD';
import EvidencePanel from '../components/EvidencePanel';
import TraversalChart from '../components/TraversalChart';
import { api } from '../services/api';
import { computeRoverYawRad } from '../utils/roverMath';
import { useMissionStore } from '../stores/useMissionStore';

describe('Lunar Ice Engine UI', () => {
  beforeEach(() => {
    useMissionStore.setState({
      siteId: 'Faustini_F2_DSC',
      cprThreshold: 1.0,
      dopThreshold: 0.13,
      maxSlopeDeg: 12.0,
    });
  });

  it('renders Lunar Ice Engine branding and synthetic/no-SAR provenance badge honestly', () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <Header
          health={{
            status: 'NOMINAL',
            version: '3.0.0',
            datasets_ready: true,
            data_provenance: 'measured_dem_no_sar',
            default_site: 'Faustini_F2_DSC',
            dataset_files: {},
          }}
          scene={{
            site_id: 'Faustini_F2_DSC',
            site_name: 'Faustini Crater F2',
            site_lonlat: [82.31, -87.39],
            shape: [1000, 1000],
            pixel_size_m: 5,
            bounds_m: { minx: 75946, miny: 8093, maxx: 80946, maxy: 13093 },
            z_min: -2895,
            z_max: -2690,
            crs_name: 'Moon2000_spole',
            crs_wkt: '',
            data_provenance: 'measured_dem_no_sar',
            is_synthetic: true,
            has_sar: false,
            interpolated_pct: 91.65,
            provenance: {},
            sun_azimuth_deg: 310,
            sun_elevation_deg: 1.5,
            earth_azimuth_deg: 0,
            earth_elevation_deg: 3,
            ephemeris_source: 'spice_de440',
          }}
          sites={[
            {
              site_id: 'Faustini_F2_DSC',
              name: 'Faustini F2',
              lat_deg: -87.39,
              lon_deg_e: 82.31,
              diameter_km: 1.1,
              aoi_half_km: 2.5,
              in_lola_87s_5m: true,
              verified: true,
              source: 'ISRO/PRL',
              local_measured_dem_ready: true,
            },
          ]}
        />
      </QueryClientProvider>
    );

    expect(screen.getByText('Lunar Ice Engine')).toBeInTheDocument();
    expect(screen.getByText(/LOLA 5 m\/px/)).toBeInTheDocument();
    expect(screen.getByText(/91.7% interp/)).toBeInTheDocument();
    expect(screen.getByText(/MEASURED DEM · NO LOCAL SAR/)).toBeInTheDocument();
  });

  it('updates store parameters when sliders change (F-01 state flow)', () => {
    const s = useMissionStore.getState();
    s.setMaxSlopeDeg(14.5);
    s.setProbThreshold(0.6);
    expect(useMissionStore.getState().maxSlopeDeg).toBe(14.5);
    expect(useMissionStore.getState().probThreshold).toBe(0.6);
  });

  it('displays TelemetryHUD metrics and invokes playback callbacks', () => {
    const onPlay = vi.fn();
    const onReset = vi.fn();
    render(
      <TelemetryHUD
        currentWaypoint={{
          seq: 0,
          x: 78000,
          y: 10000,
          lonlat: [82.31, -87.39],
          elevation: -2800,
          slope: 4.5,
          battery_soc: 88.2,
          battery_wh: 1587,
          temperature_k: 215,
          heading: 45,
          sun_exposure: 0.42,
          speed_ms: 0.08,
          pitch: 1.2,
          roll: -0.4,
          distance_from_start: 120,
          target_distance: 880,
          elapsed_s: 1500,
          wait_s: 0,
          lit: true,
        }}
        currentIndex={0}
        totalWaypoints={24}
        progress={0.1}
        isPlaying={false}
        playbackSpeed={25}
        planStats={null}
        onPlay={onPlay}
        onPause={() => undefined}
        onReset={onReset}
        onSeekProgress={() => undefined}
        onSpeedChange={() => undefined}
      />
    );

    expect(screen.getByText(/88.2%/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Play Traversal' }));
    expect(onPlay).toHaveBeenCalledTimes(1);
  });

  it('wires EvidencePanel probability slider into Zustand store and API raster URL (F-01)', () => {
    render(
      <EvidencePanel
        selectedIceTarget={null}
        selectedLandingZone={null}
        waypoints={[]}
        isLoading={false}
      />
    );
    const slider = screen.getByLabelText('Candidate Probability Cutoff');
    fireEvent.change(slider, { target: { value: '0.70' } });
    const nextProb = useMissionStore.getState().probThreshold;
    expect(nextProb).toBeCloseTo(0.7, 4);
    const rasterUrl = api.iceRasterUrl('Faustini_F2_DSC', 1.0, 0.13, nextProb, 2);
    expect(rasterUrl).toContain('prob_threshold=0.70');
  });

  it('renders TraversalChart across both tabs without Recharts yAxisId invariant errors', () => {
    const wps = [
      {
        seq: 0,
        x: 78000,
        y: 10000,
        lonlat: [82.31, -87.39] as [number, number],
        elevation: -2800,
        slope: 3.5,
        battery_soc: 100,
        battery_wh: 1800,
        temperature_k: 240,
        heading: 45,
        sun_exposure: 0,
        speed_ms: 0.08,
        pitch: 1.0,
        roll: 0,
        distance_from_start: 0,
        target_distance: 500,
        elapsed_s: 0,
        wait_s: 0,
        lit: false,
      },
      {
        seq: 1,
        x: 78200,
        y: 10300,
        lonlat: [82.32, -87.39] as [number, number],
        elevation: -2810,
        slope: 7.2,
        battery_soc: 92,
        battery_wh: 1656,
        temperature_k: 235,
        heading: 45,
        sun_exposure: 0,
        speed_ms: 0.075,
        pitch: -2.0,
        roll: 0.2,
        distance_from_start: 360,
        target_distance: 140,
        elapsed_s: 4500,
        wait_s: 0,
        lit: false,
      },
    ];
    render(
      <TraversalChart waypoints={wps} currentIndex={0} maxSlopeDeg={15} reserveSocPct={20} />
    );
    expect(screen.getByText('Traverse Profile')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Battery SoC & Sun' }));
    expect(screen.getByRole('button', { name: 'Battery SoC & Sun' })).toBeInTheDocument();
  });

  it('computes yaw in Three.js East=+X / North=-Z convention correctly (F-03)', () => {
    // North motion: dx=0, dy=+10 -> rotor forward +Z rotates to -Z (yaw = pi)
    expect(Math.abs(computeRoverYawRad(0, 10))).toBeCloseTo(Math.PI, 5);
    // East motion: dx=+10, dy=0 -> +X (+pi/2)
    expect(computeRoverYawRad(10, 0)).toBeCloseTo(Math.PI / 2, 5);
    // West motion: dx=-10, dy=0 -> -X (-pi/2)
    expect(computeRoverYawRad(-10, 0)).toBeCloseTo(-Math.PI / 2, 5);
    // South motion: dx=0, dy=-10 -> +Z (0)
    expect(computeRoverYawRad(0, -10)).toBeCloseTo(0, 5);
  });
});
