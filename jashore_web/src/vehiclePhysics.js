/**
 * Small, deterministic arcade vehicle model.
 *
 * The model deliberately uses a bicycle-like yaw rate plus a decaying lateral
 * velocity. It is intended for a browser prototype, not a survey-grade vehicle
 * dynamics simulation. Distances are metres, speeds are metres/second and dt is
 * seconds. Keeping this module free of Three.js makes the handling rules easy
 * to test without a GPU or a browser.
 */

export const VEHICLE_CONFIG = Object.freeze({
  maxForwardSpeed: 32, // about 115 km/h
  maxReverseSpeed: 9,
  acceleration: 7.5,
  reverseAcceleration: 4.5,
  brakeDeceleration: 17,
  handbrakeDeceleration: 10,
  rollingDrag: 0.42,
  aerodynamicDrag: 0.009,
  steeringRate: 4.8,
  steeringReturnRate: 6.5,
  maxSteerAngle: 0.38,
  wheelbase: 2.75,
  grip: 8.5,
  handbrakeGrip: 1.35,
  handbrakeYawBoost: 1.3,
  collisionBounce: -0.14,
});

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const moveToward = (value, target, amount) => {
  if (value < target) return Math.min(target, value + amount);
  if (value > target) return Math.max(target, value - amount);
  return target;
};

export function createVehicleState({ x = 0, z = 0, yaw = 0 } = {}) {
  return {
    x,
    z,
    yaw,
    speed: 0,
    lateralSpeed: 0,
    steering: 0,
    velocityX: 0,
    velocityZ: 0,
    collision: false,
  };
}

export function vehicleSpeedKmh(state) {
  return Math.abs(state.speed || 0) * 3.6;
}

export function vehicleGear(state) {
  if (state.speed < -0.15) return 'R';
  if (Math.abs(state.speed) < 0.15) return 'N';
  return 'D';
}

/**
 * Advance one physics tick.
 *
 * controls: forward, backward, left, right, handbrake (booleans), or steer
 *           (a number from -1 to 1).
 * options.move(position, delta, radius): optional collision-aware mover. It
 *   should mutate position and return it, like the world's collision system.
 * options.bounds: optional { minX, maxX, minY, maxY } in projected map space.
 *   The world uses z = -mapY when converting to Three.js coordinates.
 */
export function stepVehicle(state, controls = {}, dt = 1 / 60, options = {}) {
  const config = { ...VEHICLE_CONFIG, ...(options.config || {}) };
  const step = clamp(Number(dt) || 0, 0, 0.05);
  if (step <= 0) return state;

  const forward = Boolean(controls.forward || controls.throttle);
  const backward = Boolean(controls.backward || controls.brake);
  const handbrake = Boolean(controls.handbrake);
  const steerInput = clamp(
    Number(controls.steer) || ((controls.right ? 1 : 0) - (controls.left ? 1 : 0)),
    -1,
    1,
  );

  let speed = Number.isFinite(state.speed) ? state.speed : 0;
  const direction = forward === backward ? 0 : forward ? 1 : -1;
  if (direction > 0) {
    if (speed < -0.2) speed = moveToward(speed, 0, config.brakeDeceleration * step);
    else speed += config.acceleration * step;
  } else if (direction < 0) {
    if (speed > 0.2) speed = moveToward(speed, 0, config.brakeDeceleration * step);
    else speed -= config.reverseAcceleration * step;
  } else {
    const drag = config.rollingDrag + config.aerodynamicDrag * speed * speed;
    speed = moveToward(speed, 0, drag * step);
  }
  if (handbrake) speed = moveToward(speed, 0, config.handbrakeDeceleration * step);
  speed = clamp(speed, -config.maxReverseSpeed, config.maxForwardSpeed);

  const steeringRate = steerInput === 0 ? config.steeringReturnRate : config.steeringRate;
  state.steering = moveToward(state.steering || 0, steerInput, steeringRate * step);
  const steeringAngle = state.steering * config.maxSteerAngle;
  const lowSpeedStability = clamp(Math.abs(speed) / 2.5, 0, 1);
  const yawRate = (speed / config.wheelbase)
    * Math.tan(steeringAngle)
    * lowSpeedStability
    * (handbrake ? config.handbrakeYawBoost : 1);
  state.yaw += yawRate * step;

  // Lateral velocity makes a handbrake turn feel different from ordinary
  // grip driving. It decays quickly on dry roads and more slowly with the
  // handbrake applied.
  const grip = handbrake ? config.handbrakeGrip : config.grip;
  let lateralSpeed = (Number.isFinite(state.lateralSpeed) ? state.lateralSpeed : 0)
    * Math.exp(-grip * step);
  if (handbrake && Math.abs(speed) > 2) {
    lateralSpeed += -state.steering * speed * step * 1.8;
  }

  const forwardX = Math.sin(state.yaw);
  const forwardZ = Math.cos(state.yaw);
  const rightX = Math.cos(state.yaw);
  const rightZ = -Math.sin(state.yaw);
  const velocityX = forwardX * speed + rightX * lateralSpeed;
  const velocityZ = forwardZ * speed + rightZ * lateralSpeed;
  const delta = { x: velocityX * step, z: velocityZ * step };
  const next = { x: state.x, z: state.z };
  let collided = false;

  if (typeof options.move === 'function') {
    options.move(next, delta, options.radius ?? 1.1);
    const expected = Math.hypot(delta.x, delta.z);
    const travelled = Math.hypot(next.x - state.x, next.z - state.z);
    collided = expected > 0.0001 && travelled < expected * 0.62;
  } else {
    next.x += delta.x;
    next.z += delta.z;
  }

  if (options.bounds) {
    const bounds = options.bounds;
    const boundedX = clamp(next.x, bounds.minX, bounds.maxX);
    const boundedZ = clamp(next.z, bounds.minZ ?? -bounds.maxY, bounds.maxZ ?? -bounds.minY);
    if (boundedX !== next.x || boundedZ !== next.z) collided = true;
    next.x = boundedX;
    next.z = boundedZ;
  }

  if (collided) {
    speed *= config.collisionBounce;
    lateralSpeed *= -0.2;
    if (Math.abs(speed) < 0.35) speed = 0;
  }

  state.x = next.x;
  state.z = next.z;
  state.speed = speed;
  state.lateralSpeed = lateralSpeed;
  state.velocityX = forwardX * speed + rightX * lateralSpeed;
  state.velocityZ = forwardZ * speed + rightZ * lateralSpeed;
  state.collision = collided;
  return state;
}
