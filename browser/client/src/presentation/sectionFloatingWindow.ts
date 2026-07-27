import {
  SECTION_WINDOW_FEATURES,
  SECTION_WINDOW_HEIGHT,
  SECTION_WINDOW_NAME,
  SECTION_WINDOW_ROOT_ID,
  SECTION_WINDOW_TITLE,
  SECTION_WINDOW_WIDTH,
} from "./constants/sectionWindowConstants";

interface DocumentPictureInPictureApi {
  window: Window | null;
  requestWindow(options: { width: number; height: number; disallowReturnToOpener?: boolean }): Promise<Window>;
}

declare global {
  interface Window {
    documentPictureInPicture?: DocumentPictureInPictureApi;
  }
}

/** Open a separate always-on-top Section window when the browser supports it. */
export async function openSectionFloatingWindow(current: Window | null): Promise<Window | null> {
  if (current && !current.closed) {
    current.focus();
    return current;
  }
  const floatingApi = window.documentPictureInPicture;
  if (floatingApi) return openPictureInPicture(floatingApi);
  return window.open("", SECTION_WINDOW_NAME, SECTION_WINDOW_FEATURES);
}

/** Prepare the floating document and return its React portal root. */
export function ensureSectionWindowRoot(popup: Window): HTMLElement {
  const existing = popup.document.getElementById(SECTION_WINDOW_ROOT_ID);
  if (existing) return existing;
  prepareDocument(popup.document);
  const root = popup.document.createElement("div");
  root.id = SECTION_WINDOW_ROOT_ID;
  popup.document.body.appendChild(root);
  return root;
}

async function openPictureInPicture(api: DocumentPictureInPictureApi): Promise<Window | null> {
  try {
    return await api.requestWindow({
      width: SECTION_WINDOW_WIDTH,
      height: SECTION_WINDOW_HEIGHT,
      disallowReturnToOpener: true,
    });
  } catch {
    return window.open("", SECTION_WINDOW_NAME, SECTION_WINDOW_FEATURES);
  }
}

function prepareDocument(target: Document): void {
  target.title = SECTION_WINDOW_TITLE;
  target.body.className = "section-window-body";
  copyRootAppearance(target.documentElement);
  copyStyles(target);
}

function copyRootAppearance(target: HTMLElement): void {
  target.className = document.documentElement.className;
  target.dataset.theme = document.documentElement.dataset.theme;
  target.style.cssText = document.documentElement.style.cssText;
}

function copyStyles(target: Document): void {
  document.querySelectorAll('style, link[rel="stylesheet"]').forEach(source => {
    const clone = source.cloneNode(true) as HTMLElement;
    if (source instanceof HTMLLinkElement && clone instanceof HTMLLinkElement) clone.href = source.href;
    target.head.appendChild(clone);
  });
}

