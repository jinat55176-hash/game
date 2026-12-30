import * as THREE from 'three';

export function material(color, options = {}) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: 0.82,
    metalness: 0.02,
    ...options,
  });
}

export function box(width, height, depth, color, options = {}) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(width, height, depth), material(color, options));
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

export function makeTextSprite(text, { color = '#fff4d6', background = 'rgba(8,18,24,.78)' } = {}) {
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 128;
  const context = canvas.getContext('2d');
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = background;
  context.fillRect(8, 18, 496, 92);
  context.strokeStyle = 'rgba(244,199,108,.65)';
  context.lineWidth = 3;
  context.strokeRect(8, 18, 496, 92);
  context.fillStyle = color;
  context.font = '700 32px Arial, sans-serif';
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillText(text, 256, 65, 470);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthWrite: false,
  }));
  sprite.scale.set(34, 8.5, 1);
  return sprite;
}

export function createHumanoid({ shirt = 0x527b8c, pants = 0x283746, backpack = true, scale = 1 } = {}) {
  const group = new THREE.Group();
  const skin = material(0xb97955, { roughness: 0.9 });
  const shirtMaterial = material(shirt);
  const pantsMaterial = material(pants);
  const dark = material(0x17232b);

  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.38, 0.86, 8), shirtMaterial);
  body.position.y = 1.15;
  group.add(body);

  const head = new THREE.Mesh(new THREE.SphereGeometry(0.28, 12, 8), skin);
  head.position.y = 1.88;
  group.add(head);

  const hair = new THREE.Mesh(new THREE.SphereGeometry(0.285, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2), dark);
  hair.position.y = 1.94;
  group.add(hair);

  const face = box(0.22, 0.07, 0.04, 0x202a30);
  face.position.set(0, 1.87, 0.265);
  group.add(face);

  const legGeometry = new THREE.CylinderGeometry(0.11, 0.13, 0.72, 6);
  const leftLeg = new THREE.Mesh(legGeometry, pantsMaterial);
  leftLeg.position.set(-0.17, 0.43, 0);
  const rightLeg = new THREE.Mesh(legGeometry, pantsMaterial);
  rightLeg.position.set(0.17, 0.43, 0);
  group.add(leftLeg, rightLeg);

  const armGeometry = new THREE.CylinderGeometry(0.09, 0.11, 0.68, 6);
  const leftArm = new THREE.Mesh(armGeometry, shirtMaterial);
  leftArm.position.set(-0.43, 1.18, 0);
  const rightArm = new THREE.Mesh(armGeometry, shirtMaterial);
  rightArm.position.set(0.43, 1.18, 0);
  group.add(leftArm, rightArm);

  if (backpack) {
    const bag = box(0.48, 0.52, 0.22, 0x7b6548);
    bag.position.set(0, 1.18, -0.32);
    group.add(bag);
    const strap = box(0.52, 0.07, 0.05, 0x3c3429);
    strap.position.set(0, 1.38, -0.44);
    group.add(strap);
  }

  group.scale.setScalar(scale);
  group.userData.limbs = { leftLeg, rightLeg, leftArm, rightArm };
  group.traverse((object) => {
    if (object.isMesh) {
      object.castShadow = true;
      object.receiveShadow = true;
    }
  });
  return group;
}

export function createCar(color = 0xb64f45) {
  const group = new THREE.Group();
  const body = box(1.8, 0.55, 3.6, color, { metalness: 0.25, roughness: 0.45 });
  body.position.y = 0.62;
  group.add(body);

  const cabin = box(1.5, 0.55, 1.65, 0x31454f, { metalness: 0.15, roughness: 0.3 });
  cabin.position.set(0, 1.08, -0.25);
  group.add(cabin);

  const windshield = box(1.32, 0.32, 0.05, 0x8bb7c4, { metalness: 0.4, roughness: 0.15 });
  windshield.position.set(0, 1.12, 0.59);
  group.add(windshield);

  const wheelGeometry = new THREE.CylinderGeometry(0.32, 0.32, 0.18, 10);
  const wheelMaterial = material(0x172027, { roughness: 0.95 });
  const wheels = [];
  for (const x of [-0.96, 0.96]) {
    for (const z of [-1.12, 1.12]) {
      const wheel = new THREE.Mesh(wheelGeometry, wheelMaterial);
      wheel.rotation.z = Math.PI / 2;
      wheel.position.set(x, 0.36, z);
      wheel.castShadow = true;
      group.add(wheel);
      wheels.push(wheel);
    }
  }

  for (const x of [-0.55, 0.55]) {
    const headlight = box(0.28, 0.16, 0.07, 0xffe4a3, { emissive: 0xffc56b, emissiveIntensity: 1.5 });
    headlight.position.set(x, 0.66, 1.84);
    group.add(headlight);
    const taillight = box(0.25, 0.14, 0.07, 0xa83232, { emissive: 0x8f1717, emissiveIntensity: 1 });
    taillight.position.set(x, 0.66, -1.84);
    group.add(taillight);
  }

  group.userData.wheels = wheels;
  group.traverse((object) => {
    if (object.isMesh) object.receiveShadow = true;
  });
  return group;
}

export function createBoat(color = 0x80563c) {
  const group = new THREE.Group();
  const hull = box(1.5, 0.42, 3.8, color);
  hull.position.y = 0.35;
  group.add(hull);
  const rim = box(1.7, 0.12, 4.0, 0x3d3029);
  rim.position.y = 0.6;
  group.add(rim);
  const cabin = box(1.0, 0.65, 1.1, 0x52716a);
  cabin.position.set(0, 0.95, -0.5);
  group.add(cabin);
  const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 2.8, 6), material(0x4b3528));
  mast.position.set(0, 1.8, 0.8);
  group.add(mast);
  group.traverse((object) => {
    if (object.isMesh) object.castShadow = true;
  });
  return group;
}

export function createTree({ palm = false, scale = 1 } = {}) {
  const group = new THREE.Group();
  const trunk = new THREE.Mesh(
    new THREE.CylinderGeometry(palm ? 0.22 : 0.28, palm ? 0.34 : 0.42, palm ? 4.8 : 3.2, 6),
    material(palm ? 0x72533a : 0x5c4632),
  );
  trunk.position.y = palm ? 2.4 : 1.6;
  trunk.castShadow = true;
  group.add(trunk);

  if (palm) {
    for (let index = 0; index < 6; index += 1) {
      const leaf = new THREE.Mesh(
        new THREE.ConeGeometry(0.72, 3.8, 5),
        material(index % 2 ? 0x4f8b4c : 0x69a452, { side: THREE.DoubleSide }),
      );
      const angle = (index / 6) * Math.PI * 2;
      leaf.position.set(Math.cos(angle) * 1.25, 5.0, Math.sin(angle) * 1.25);
      leaf.rotation.z = Math.PI / 2.7;
      leaf.rotation.y = -angle;
      leaf.castShadow = true;
      group.add(leaf);
    }
  } else {
    const lower = new THREE.Mesh(new THREE.ConeGeometry(2.3, 4.4, 7), material(0x477b45));
    lower.position.y = 3.8;
    lower.castShadow = true;
    group.add(lower);
    const upper = new THREE.Mesh(new THREE.ConeGeometry(1.65, 3.5, 7), material(0x5b9450));
    upper.position.y = 5.4;
    upper.castShadow = true;
    group.add(upper);
  }

  group.scale.setScalar(scale);
  return group;
}

export function createLamp() {
  const group = new THREE.Group();
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.11, 4.2, 6), material(0x34454a, { metalness: 0.5 }));
  pole.position.y = 2.1;
  group.add(pole);
  const bulb = new THREE.Mesh(
    new THREE.SphereGeometry(0.2, 8, 6),
    material(0xffd58a, { emissive: 0xffbd62, emissiveIntensity: 2 }),
  );
  bulb.position.y = 4.25;
  group.add(bulb);
  return group;
}
