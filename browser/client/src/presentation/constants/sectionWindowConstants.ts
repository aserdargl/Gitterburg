import { activeBrand } from "../../branding/brandCatalog";

export const SECTION_WINDOW_NAME = `${activeBrand().key}-section-controls`;
export const SECTION_WINDOW_TITLE = `${activeBrand().displayName} - Section Controls`;
export const SECTION_WINDOW_ROOT_ID = "section-window-root";
export const SECTION_WINDOW_WIDTH = 460;
export const SECTION_WINDOW_HEIGHT = 520;
export const SECTION_WINDOW_FEATURES = `popup=yes,width=${SECTION_WINDOW_WIDTH},height=${SECTION_WINDOW_HEIGHT},resizable=yes,scrollbars=yes`;
