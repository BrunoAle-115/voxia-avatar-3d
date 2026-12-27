import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

export interface LoadedVoxIA {
  root: THREE.Group;
  morphMeshes: THREE.Mesh[];
  bones: Record<string, THREE.Bone>;
  morphNames: string[];
  size: THREE.Vector3;
  center: THREE.Vector3;
}

/**
 * Loads the VoxIA GLB, binds all morph-target meshes (head, eyelids, lashes,
 * brows, teeth, tongue), extracts named skeleton bones, and normalizes materials.
 */
export async function loadVoxIA(url: string): Promise<LoadedVoxIA> {
  const loader = new GLTFLoader();
  const gltf = await loader.loadAsync(url);
  const root = gltf.scene;

  const morphMeshes: THREE.Mesh[] = [];
  const morphSet = new Set<string>();
  const bones: Record<string, THREE.Bone> = {};

  root.traverse((obj) => {
    if ((obj as THREE.Bone).isBone) {
      bones[obj.name] = obj as THREE.Bone;
    }
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh) {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      if (mesh.morphTargetDictionary && mesh.morphTargetInfluences) {
        morphMeshes.push(mesh);
        for (const k of Object.keys(mesh.morphTargetDictionary)) {
          morphSet.add(k);
        }
      }
      // Subtle PBR polish for crisp browser rendering
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const m of mats) {
        const std = m as THREE.MeshStandardMaterial;
        if (!std || !std.isMeshStandardMaterial) continue;
        if (std.name.includes('HEADSET_CYAN')) {
          std.emissive = new THREE.Color('#38C9F4');
          std.emissiveIntensity = 1.9;
        }
        if (std.name.includes('EYE_IRIS')) {
          std.roughness = 0.08;
        }
        if (std.name.includes('HEAD_SKIN') || std.name.includes('BODY_SKIN') || std.name.includes('EYELID_SKIN')) {
          std.roughness = 0.56;
        }
        if (std.name.includes('ORAL_CAVITY')) {
          std.color.set('#5A1D24');
          std.roughness = 0.85;
        }
        if (std.name.includes('HAIR_CHESTNUT')) {
          std.side = THREE.DoubleSide;
          std.roughness = 0.58;
        }
      }
    }
  });

  const box = new THREE.Box3().setFromObject(root);
  const size = new THREE.Vector3();
  const center = new THREE.Vector3();
  box.getSize(size);
  box.getCenter(center);

  return {
    root,
    morphMeshes,
    bones,
    morphNames: Array.from(morphSet).sort(),
    size,
    center,
  };
}
