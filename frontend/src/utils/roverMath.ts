/**
 * Compute rover yaw angle in radians for the Three.js scene frame.
 *
 * Scene axes: East = +X, Up = +Y, North = -Z.
 * Raster/map coordinates: +x = East, +y = North.
 * Rover chassis forward axis is +Z, so moving North (dy > 0 -> -Z)
 * rotates forward +Z onto -Z (yaw = pi); moving East (dx > 0 -> +X) gives yaw = +pi/2.
 */
export function computeRoverYawRad(
  dxEast: number,
  dyNorth: number,
  fallbackHeadingDeg = 0
): number {
  if (Math.hypot(dxEast, dyNorth) > 1e-4) {
    return Math.atan2(dxEast, -dyNorth);
  }
  return (fallbackHeadingDeg * Math.PI) / 180;
}
