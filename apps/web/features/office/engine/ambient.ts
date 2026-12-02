/**
 * The little things that move by themselves, so the office never looks frozen: steam over the
 * coffee machine, the server's lights, the floor lamp's light at night. Calm and slow; they run
 * only while the office is on screen (the canvas is the one place animation may loop).
 */
import type * as Phaser from "phaser";

import { lampSpot, rackLights, steamSpot } from "./furniture";

export function addAmbient(scene: Phaser.Scene): { setDark(dark: boolean): void } {
  const steam = steamSpot();
  if (steam) {
    for (let i = 0; i < 2; i++) {
      const puff = scene.add.image(steam.x, steam.y, "prop:steam").setOrigin(0, 0).setDepth(steam.y + 40).setAlpha(0);
      scene.tweens.add({
        targets: puff,
        y: { from: steam.y + 4, to: steam.y - 6 },
        alpha: { from: 0.9, to: 0 },
        duration: 2400,
        delay: i * 1200,
        repeat: -1,
      });
    }
  }
  for (const light of rackLights()) {
    const led = scene.add.image(light.x, light.y, "prop:led").setOrigin(0, 0).setTint(light.color).setDepth(light.y + 40);
    scene.tweens.add({
      targets: led,
      alpha: { from: 1, to: 0.25 },
      duration: 300 + Math.floor(Math.random() * 900),
      delay: Math.floor(Math.random() * 2000),
      hold: Math.floor(Math.random() * 1500),
      yoyo: true,
      repeat: -1,
    });
  }
  const lamp = lampSpot();
  // the lamp's warm light shows above the night shade
  const glow = lamp ? scene.add.image(lamp.x, lamp.y, "prop:lamp-glow").setDepth(20_001).setVisible(false) : null;
  return { setDark: (dark) => glow?.setVisible(dark) };
}
