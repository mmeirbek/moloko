/**
 * The office camera: zoom levels that keep the art pixel-perfect (zoom.ts), panning by drag or
 * keys, Ctrl/⌘ + wheel and pinch zoom around the pointer, and the owner's remembered zoom.
 * It moves the view only; what is drawn is the scene's business.
 */
import * as Phaser from "phaser";

import type { CameraAction, OfficeBus } from "./bus";
import { WORLD_H, WORLD_W } from "./map";
import { autoLevel, fitZoom, nearestLevel, stepLevel, zoomLevels, zoomPercent } from "./zoom";

export class OfficeCamera {
  dpr = 1;
  dragging = false;
  private levels: number[] = [1];
  private fitLevel = 1;
  private viewKey = "";
  private pinchStart: number | null = null;

  constructor(
    private readonly scene: Phaser.Scene,
    private readonly bus: OfficeBus,
    /** the zoom the owner chose (CSS px per art px), or null for automatic */
    private chosen: number | null,
    /** called after every zoom change (the scene rescales its text) */
    private readonly onZoom: () => void,
  ) {
    this.dpr = (scene.game.registry.get("dpr") as number | undefined) ?? 1;
  }

  private get cam(): Phaser.Cameras.Scene2D.Camera {
    return this.scene.cameras.main;
  }

  /** The world point at the centre of the view (Camera.midPoint is only refreshed at render). */
  viewCenter(): { x: number; y: number } {
    return { x: this.cam.scrollX + this.cam.width / 2, y: this.cam.scrollY + this.cam.height / 2 };
  }

  /** (Re)compute the zoom levels for the view's size and apply the chosen or automatic one. */
  layout(keepCenter: boolean): void {
    const cam = this.cam;
    const dpr = (this.scene.game.registry.get("dpr") as number | undefined) ?? 1;
    const w = this.scene.scale.width;
    const h = this.scene.scale.height;
    const key = `${w}x${h}@${dpr}`;
    if (keepCenter && key === this.viewKey) return;
    this.viewKey = key;
    const center = keepCenter ? this.viewCenter() : { x: WORLD_W / 2, y: WORLD_H / 2 };
    cam.setSize(w, h);
    this.dpr = dpr;
    this.fitLevel = fitZoom(w, h, WORLD_W, WORLD_H);
    this.levels = zoomLevels(dpr, this.fitLevel);
    const level =
      this.chosen !== null ? nearestLevel(this.levels, this.chosen, dpr) : autoLevel(this.levels, this.fitLevel, dpr, w / dpr);
    cam.setZoom(level);
    cam.centerOn(center.x, center.y);
    this.clamp();
    this.afterZoom();
  }

  /** Zoom to a level; `anchor` (game px) keeps the point under the finger / cursor in place. */
  private zoomTo(level: number, anchor?: { x: number; y: number }): void {
    const cam = this.cam;
    const before = cam.zoom;
    if (level === before) return;
    const center = this.viewCenter();
    let next = center;
    if (anchor) {
      const ax = anchor.x - cam.width / 2;
      const ay = anchor.y - cam.height / 2;
      next = { x: center.x + ax / before - ax / level, y: center.y + ay / before - ay / level };
    }
    cam.setZoom(level);
    cam.centerOn(next.x, next.y);
    this.clamp();
  }

  /** One step in or out (buttons, keys, Ctrl/⌘ + wheel, pinch): the owner's choice is remembered. */
  private zoomStep(direction: 1 | -1, anchor?: { x: number; y: number }): void {
    const level = stepLevel(this.levels, this.cam.zoom, direction);
    this.chosen = level / this.dpr;
    this.zoomTo(level, anchor);
    this.afterZoom();
  }

  onAction(action: CameraAction): void {
    const cam = this.cam;
    if (action === "in" || action === "out") return this.zoomStep(action === "in" ? 1 : -1);
    if (action === "fit") {
      this.chosen = null;
      cam.setZoom(this.fitLevel);
      cam.centerOn(WORLD_W / 2, WORLD_H / 2);
      this.clamp();
      this.afterZoom();
      return;
    }
    // keyboard panning: about 64 CSS px per press
    const step = Math.max(8, (64 * this.dpr) / cam.zoom);
    const dx = action === "left" ? -step : action === "right" ? step : 0;
    const dy = action === "up" ? -step : action === "down" ? step : 0;
    const center = this.viewCenter();
    cam.centerOn(center.x + dx, center.y + dy);
    this.clamp();
  }

  /** Bring a world point into view if it is outside. */
  reveal(x: number, y: number): void {
    if (!Phaser.Geom.Rectangle.Contains(this.cam.worldView, x, y)) {
      this.cam.centerOn(x, y);
      this.clamp();
    }
  }

  /** Tell React, let the scene resize its text, show the grab cursor when the office can be dragged. */
  private afterZoom(): void {
    const cam = this.cam;
    const zoom = cam.zoom;
    const pannable = cam.width / zoom < WORLD_W - 0.5 || cam.height / zoom < WORLD_H - 0.5;
    this.scene.input.setDefaultCursor(pannable ? "grab" : "default");
    this.bus.emit("zoom", {
      percent: zoomPercent(zoom, this.dpr),
      canZoomIn: zoom < this.levels.at(-1)!,
      canZoomOut: zoom > this.levels[0]!,
      fitted: zoom <= this.fitLevel,
      chosen: this.chosen,
    });
    this.onZoom();
  }

  /** Keep the office in view; centre it when it is smaller than the view. */
  clamp(): void {
    const cam = this.cam;
    const viewW = cam.width / cam.zoom;
    const viewH = cam.height / cam.zoom;
    const mid = this.viewCenter();
    const cx = viewW >= WORLD_W ? WORLD_W / 2 : Phaser.Math.Clamp(mid.x, viewW / 2, WORLD_W - viewW / 2);
    const cy = viewH >= WORLD_H ? WORLD_H / 2 : Phaser.Math.Clamp(mid.y, viewH / 2, WORLD_H - viewH / 2);
    if (Math.abs(cx - mid.x) > 0.01 || Math.abs(cy - mid.y) > 0.01) cam.centerOn(cx, cy);
  }

  /**
   * Phaser also hit-tests presses outside the canvas (it listens on the window), so a click on
   * the inspector's buttons would select the character under them. Only presses on the canvas count.
   */
  onCanvas(p: Phaser.Input.Pointer): boolean {
    return p.downElement === this.scene.game.canvas;
  }

  /** Drag to pan, Ctrl/⌘ + wheel to zoom; `onEmpty` = a press on empty floor. Returns cleanup. */
  setupInput(onEmpty: () => void): () => void {
    const input = this.scene.input;
    input.addPointer(1);
    input.on("pointerdown", (p: Phaser.Input.Pointer, over: Phaser.GameObjects.GameObject[]) => {
      if (!this.onCanvas(p)) return;
      this.dragging = over.length === 0;
      if (over.length === 0 && !input.pointer2.isDown) onEmpty();
      if (this.dragging && input.manager.defaultCursor === "grab") input.setDefaultCursor("grabbing");
    });
    input.on("pointerup", () => {
      this.dragging = false;
      if (input.manager.defaultCursor === "grabbing") input.setDefaultCursor("grab");
    });
    input.on("pointermove", (p: Phaser.Input.Pointer) => {
      if (!p.isDown || !this.dragging || input.pointer2.isDown) return;
      this.cam.scrollX -= (p.x - p.prevPosition.x) / this.cam.zoom;
      this.cam.scrollY -= (p.y - p.prevPosition.y) / this.cam.zoom;
    });
    // A plain wheel scrolls the page past the office; Ctrl/⌘ + wheel (a trackpad pinch sends
    // ctrlKey too) zooms one step at a time around the cursor. Own non-passive listener.
    const canvas = this.scene.game.canvas;
    let lastZoom = 0;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      if (e.timeStamp - lastZoom < 180) return; // a pinch is dozens of tiny events
      lastZoom = e.timeStamp;
      const rect = canvas.getBoundingClientRect();
      const scale = canvas.width / Math.max(1, rect.width);
      this.zoomStep(e.deltaY > 0 ? -1 : 1, { x: (e.clientX - rect.left) * scale, y: (e.clientY - rect.top) * scale });
    };
    canvas.addEventListener("wheel", onWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", onWheel);
  }

  /** Two fingers: pinch to zoom around the point between them (whole steps). Call every frame. */
  handlePinch(): void {
    const a = this.scene.input.pointer1;
    const b = this.scene.input.pointer2;
    if (!a.isDown || !b.isDown) {
      this.pinchStart = null;
      return;
    }
    const distance = Phaser.Math.Distance.Between(a.x, a.y, b.x, b.y);
    if (this.pinchStart === null) {
      this.pinchStart = distance;
      this.dragging = false;
      return;
    }
    const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    if (distance / this.pinchStart > 1.3) {
      this.zoomStep(1, mid);
      this.pinchStart = distance;
    } else if (distance / this.pinchStart < 0.77) {
      this.zoomStep(-1, mid);
      this.pinchStart = distance;
    }
  }
}
