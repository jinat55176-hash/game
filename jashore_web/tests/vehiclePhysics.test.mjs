import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createVehicleState,
  stepVehicle,
  vehicleGear,
  vehicleSpeedKmh,
} from '../src/vehiclePhysics.js';

test('forward input accelerates and speed telemetry is in km/h', () => {
  const state = createVehicleState();
  for (let index = 0; index < 60; index += 1) stepVehicle(state, { forward: true }, 1 / 60);
  assert.ok(state.speed > 5);
  assert.ok(vehicleSpeedKmh(state) > 18);
  assert.equal(vehicleGear(state), 'D');
});

test('backward input brakes a moving car before selecting reverse', () => {
  const state = createVehicleState();
  state.speed = 8;
  stepVehicle(state, { backward: true }, 1 / 60);
  assert.ok(state.speed < 8);
  assert.ok(state.speed >= 0);
  state.speed = 0;
  for (let index = 0; index < 5; index += 1) stepVehicle(state, { backward: true }, 1 / 60);
  assert.ok(state.speed < 0);
  assert.equal(vehicleGear(state), 'R');
});

test('steering changes heading only while the vehicle is moving', () => {
  const parked = createVehicleState();
  stepVehicle(parked, { forward: false, left: true }, 1 / 60);
  assert.equal(parked.yaw, 0);

  const moving = createVehicleState();
  moving.speed = 10;
  const initialYaw = moving.yaw;
  for (let index = 0; index < 20; index += 1) stepVehicle(moving, { right: true }, 1 / 60);
  assert.notEqual(moving.yaw, initialYaw);
});

test('collision mover reduces speed instead of passing through a wall', () => {
  const state = createVehicleState();
  state.speed = 12;
  stepVehicle(state, { forward: true }, 1 / 60, {
    move(position) {
      // Simulate a wall directly ahead: no horizontal movement is allowed.
      return position;
    },
  });
  assert.equal(state.collision, true);
  assert.ok(Math.abs(state.speed) < 12);
});

test('handbrake preserves a lateral component during a turn', () => {
  const state = createVehicleState();
  state.speed = 18;
  for (let index = 0; index < 20; index += 1) {
    stepVehicle(state, { forward: true, right: true, handbrake: true }, 1 / 60);
  }
  assert.ok(Math.abs(state.lateralSpeed) > 0.01);
});
