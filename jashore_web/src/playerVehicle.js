import * as THREE from 'three';
import { material } from './models.js';

/**
 * Original procedural player vehicle. No GTA or other third-party vehicle
 * assets are used. The model is intentionally lightweight enough for the
 * low-spec Phase 1 prototype while retaining a readable third-person silhouette.
 */
export function createPlayerVehicle({ color = 0x9b3f36 } = {}) {
  const group = new THREE.Group();
  group.name = 'Player_Vehicle_Original_Prototype';

  const paint = material(color, { metalness: 0.52, roughness: 0.3 });
  const darkPaint = material(0x202a31, { metalness: 0.35, roughness: 0.42 });
  const trim = material(0x11191f, { metalness: 0.25, roughness: 0.72 });
  const glass = material(0x6f9eaf, {
    metalness: 0.42,
    roughness: 0.16,
    transparent: true,
    opacity: 0.88,
  });
  const silver = material(0xaab7ba, { metalness: 0.8, roughness: 0.24 });
  const rubber = material(0x11171b, { roughness: 0.96 });
  const headlightMaterial = material(0xffedb0, {
    emissive: 0xffc56b,
    emissiveIntensity: 1.8,
    roughness: 0.25,
  });
  const tailMaterial = material(0xb52f2f, {
    emissive: 0x8f1717,
    emissiveIntensity: 0.8,
    roughness: 0.3,
  });

  const addBox = (width, height, depth, meshMaterial, x, y, z, parent = group) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(width, height, depth), meshMaterial);
    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  };

  // Lower body, bonnet and boot give the car a recognisable saloon profile.
  addBox(1.92, 0.5, 4.15, paint, 0, 0.64, 0);
  addBox(1.78, 0.2, 1.18, paint, 0, 0.96, 1.28);
  addBox(1.78, 0.22, 0.82, paint, 0, 0.94, -1.55);
  addBox(1.96, 0.13, 0.18, trim, 0, 0.43, 2.08);
  addBox(1.96, 0.13, 0.18, trim, 0, 0.43, -2.08);

  // Cabin and glazing. Separate panels keep the windows visible without a
  // texture download or an expensive environment map.
  addBox(1.52, 0.62, 1.72, darkPaint, 0, 1.16, -0.28);
  addBox(1.4, 0.12, 1.28, paint, 0, 1.52, -0.36);
  addBox(1.3, 0.42, 0.055, glass, 0, 1.2, 0.61);
  addBox(1.3, 0.38, 0.055, glass, 0, 1.2, -1.17);
  addBox(0.055, 0.4, 1.28, glass, -0.77, 1.2, -0.28);
  addBox(0.055, 0.4, 1.28, glass, 0.77, 1.2, -0.28);
  // Paint pillars make the glass read as a cabin rather than a solid block.
  for (const x of [-0.7, 0.7]) {
    addBox(0.09, 0.62, 0.1, paint, x, 1.18, 0.56);
    addBox(0.09, 0.62, 0.1, paint, x, 1.18, -1.12);
  }

  // Bumpers, grille and lamps.
  addBox(1.5, 0.2, 0.08, trim, 0, 0.66, 2.11);
  addBox(0.72, 0.16, 0.06, silver, 0, 0.69, 2.16);
  const headlights = [];
  const taillights = [];
  for (const x of [-0.62, 0.62]) {
    headlights.push(addBox(0.34, 0.18, 0.07, headlightMaterial, x, 0.78, 2.12));
    taillights.push(addBox(0.3, 0.16, 0.07, tailMaterial, x, 0.76, -2.12));
  }
  addBox(0.56, 0.16, 0.035, silver, 0, 0.48, -2.14);

  // Side mirrors and door handles are small but help the chase-camera view.
  for (const x of [-1.02, 1.02]) {
    addBox(0.22, 0.12, 0.28, darkPaint, x, 1.18, 0.38);
    addBox(0.05, 0.06, 0.28, silver, x > 0 ? 0.98 : -0.98, 0.91, -0.25);
  }

  const wheelGeometry = new THREE.CylinderGeometry(0.37, 0.37, 0.24, 14);
  const rimGeometry = new THREE.CylinderGeometry(0.19, 0.19, 0.255, 10);
  const wheels = [];
  const frontWheels = [];
  for (const x of [-1.02, 1.02]) {
    for (const z of [-1.34, 1.34]) {
      const steerPivot = new THREE.Group();
      steerPivot.position.set(x, 0.39, z);
      const spin = new THREE.Group();
      steerPivot.add(spin);
      const tyre = new THREE.Mesh(wheelGeometry, rubber);
      tyre.rotation.z = Math.PI / 2;
      tyre.castShadow = true;
      spin.add(tyre);
      const rim = new THREE.Mesh(rimGeometry, silver);
      rim.rotation.z = Math.PI / 2;
      spin.add(rim);
      group.add(steerPivot);
      wheels.push(spin);
      if (z > 0) frontWheels.push(steerPivot);
    }
  }

  group.userData.wheels = wheels;
  group.userData.frontWheels = frontWheels;
  group.userData.brakeLights = taillights;
  group.userData.headlights = headlights;
  group.userData.wheelRadius = 0.37;
  group.traverse((object) => {
    if (object.isMesh) {
      object.castShadow = true;
      object.receiveShadow = true;
    }
  });
  return group;
}
