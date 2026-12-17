"use client";

/**
 * Manual photo cropping (client request 2026-12-17). The administrator sees the whole original photograph, drags it
 * (mouse or touch), zooms (wheel, pinch, slider or buttons) and sees a live preview of the exact circle the public
 * profile shows. Nothing is decided automatically: no face detection, no centre crop. A new photo opens fitted
 * whole inside the circle; "Fit whole photo" and "Reset" return to that or to the last saved position. "Apply photo"
 * sends the chosen square to the server, which cuts exactly those pixels from the stored original (area past the
 * edges stays transparent, never a new background). "Cancel" changes nothing.
 * Cropper: react-easy-crop (MIT).
 */
import { Minus, Plus, RotateCcw, Shrink } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import Cropper, { type Area, type Point } from "react-easy-crop";
import "react-easy-crop/react-easy-crop.css";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, errorMessage } from "@/lib/api";

export type PhotoSource = { id: string; url: string; width: number; height: number };
export type SavedCrop = { x: number; y: number; size: number };
type Cropped = { id: string; url: string };

const MAX_ZOOM = 4;

/** Zoom at which the whole photograph fits inside the circle (its diagonal equals the circle's diameter). At zoom 1
 * the photo's shorter side fills the circle. */
function fitZoom(w: number, h: number) {
  return Math.min(w, h) / Math.hypot(w, h);
}

export function PhotoCropDialog({ open, source, saved, onCancel, onApplied }: {
  open: boolean; source: PhotoSource | null; saved: SavedCrop | null;
  onCancel: () => void; onApplied: (photo: Cropped) => void;
}) {
  if (!source) return null;
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onCancel(); }}>
      <DialogContent className="max-h-[calc(100dvh-1rem)] gap-3 overflow-y-auto sm:max-w-3xl" data-testid="photo-crop-dialog">
        <DialogHeader>
          <DialogTitle>Adjust profile photo</DialogTitle>
          <DialogDescription>
            Drag the photo to position it and zoom in or out. The circle shows exactly what visitors will see. The
            photo itself and its background are not changed.
          </DialogDescription>
        </DialogHeader>
        {/* keyed by the photo: a new photo always starts from its own initial position */}
        <CropEditor key={`${source.id}:${saved ? JSON.stringify(saved) : "new"}`} source={source} saved={saved}
                    onCancel={onCancel} onApplied={onApplied} />
      </DialogContent>
    </Dialog>
  );
}

function CropEditor({ source, saved, onCancel, onApplied }: {
  source: PhotoSource; saved: SavedCrop | null; onCancel: () => void; onApplied: (photo: Cropped) => void;
}) {
  const fit = fitZoom(source.width, source.height);
  const minZoom = Math.min(fit * 0.8, 1);
  const initialPixels = useMemo<Area | undefined>(
    () => (saved ? { x: saved.x, y: saved.y, width: saved.size, height: saved.size } : undefined), [saved]);
  const [crop, setCrop] = useState<Point>({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(saved ? 1 : fit);
  const [area, setArea] = useState<Area | null>(null);
  const [pixels, setPixels] = useState<Area | null>(null);
  const [resetKey, setResetKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onComplete = useCallback((a: Area, p: Area) => {
    setArea(a);
    setPixels(p);
  }, []);

  function fitWhole() {
    setCrop({ x: 0, y: 0 });
    setZoom(fit);
  }

  function reset() {
    setCrop({ x: 0, y: 0 });
    setZoom(saved ? 1 : fit);
    setResetKey((k) => k + 1); // re-mounts the cropper so a saved position is applied again
  }

  async function apply() {
    if (!pixels) return;
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<Cropped>("/admin/identities/photos/crop", {
        source_asset_id: source.id, x: pixels.x, y: pixels.y, size: Math.max(pixels.width, pixels.height),
      });
      onApplied({ id: r.id, url: r.url });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  const step = (d: number) => setZoom((z) => Math.min(MAX_ZOOM, Math.max(minZoom, +(z + d).toFixed(3))));

  return (
    <div className="grid gap-4 md:grid-cols-[1fr_12rem]">
      <div className="space-y-3">
        <div className="relative h-[min(60dvh,26rem)] min-h-64 w-full overflow-hidden rounded-lg bg-[repeating-conic-gradient(#2a2a2d_0%_25%,#1c1c1e_0%_50%)] bg-[length:20px_20px]"
             data-testid="photo-crop-area">
          <Cropper key={resetKey} image={source.url} crop={crop} zoom={zoom} aspect={1} cropShape="round"
                   showGrid={false} minZoom={minZoom} maxZoom={MAX_ZOOM} zoomSpeed={0.15} restrictPosition={false}
                   objectFit="contain" initialCroppedAreaPixels={resetKey === 0 || saved ? initialPixels : undefined}
                   onCropChange={setCrop} onZoomChange={setZoom} onCropComplete={onComplete}
                   disableAutomaticStylesInjection keyboardStep={4}
                   mediaProps={{ alt: "Original photograph", crossOrigin: undefined }}
                   classes={{ cropAreaClassName: "!border-2 !border-[#c9a961] !text-black/55" }} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" size="icon-sm" variant="outline" onClick={() => step(-0.1)} aria-label="Zoom out"><Minus aria-hidden /></Button>
          <label className="flex min-w-40 flex-1 items-center gap-2 text-xs text-muted-foreground">
            <span className="sr-only">Zoom</span>
            <input type="range" min={minZoom} max={MAX_ZOOM} step={0.01} value={zoom} aria-label="Zoom"
                   onChange={(e) => setZoom(Number(e.target.value))} className="w-full accent-[#c9a961]" />
          </label>
          <Button type="button" size="icon-sm" variant="outline" onClick={() => step(0.1)} aria-label="Zoom in"><Plus aria-hidden /></Button>
          <Button type="button" size="sm" variant="outline" onClick={fitWhole}><Shrink aria-hidden /> Fit whole photo</Button>
          <Button type="button" size="sm" variant="ghost" onClick={reset}><RotateCcw aria-hidden /> Reset</Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Tip: drag with the mouse or a finger; zoom with the mouse wheel, a two-finger pinch or the slider. Arrow keys
          move the photo when the editor is focused. Space left around a fitted photo stays transparent.</p>
      </div>
      <div className="space-y-2">
        <p className="text-sm font-medium">Preview</p>
        <CirclePreview url={source.url} area={area} ratio={source.height / source.width} />
        <p className="text-xs text-muted-foreground">As shown on the public profile after you save and publish.</p>
      </div>
      {error && <p role="alert" className="text-sm text-destructive md:col-span-2">{error}</p>}
      <DialogFooter className="md:col-span-2">
        <Button type="button" variant="outline" onClick={onCancel} disabled={busy}>Cancel</Button>
        <Button type="button" onClick={apply} disabled={busy || !pixels}>{busy ? "Applying…" : "Apply photo"}</Button>
      </DialogFooter>
    </div>
  );
}

/** The public profile's photo circle (black background, gold border), showing the area chosen in the editor. */
function CirclePreview({ url, area, ratio }: { url: string; area: Area | null; ratio: number }) {
  const size = 140; // inside the 2 px border
  const style = area ? (() => {
    const w = (size * 100) / area.width;
    return { width: w, height: w * ratio, left: (-area.x / 100) * w, top: (-area.y / 100) * w * ratio };
  })() : null;
  return (
    <div className="grid place-items-center rounded-lg bg-[#0b0b0c] p-4" data-testid="photo-crop-preview">
      <div className="relative size-36 overflow-hidden rounded-full border-2 border-[#c9a961] bg-[#0b0b0c]">
        {style && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={url} alt="Preview of the profile photo" className="absolute max-w-none" style={style} draggable={false} />
        )}
      </div>
    </div>
  );
}
