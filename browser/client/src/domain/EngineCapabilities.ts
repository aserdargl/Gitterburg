/** Features currently exposed by the shared Gitterburg engine. */
export interface EngineCapabilities {
  apiVersion: string;
  engine: string;
  preview: PreviewCapabilities;
  fusion: FusionCapabilities;
  texture: TextureCapabilities;
  navigation: NavigationCapabilities;
  migration: MigrationCapability[];
}

export interface PreviewCapabilities {
  family: string;
  label: string;
  mode: string;
  structures: string[];
  morphologies: string[];
  families: PreviewFamilyCapabilities[];
}

export interface PreviewFamilyCapabilities {
  family: string;
  label: string;
  mode: string;
  modes?: string[];
  structures: string[];
  morphologies: string[];
}

export interface MigrationCapability {
  name: string;
  status: "available" | "planned" | "desktop";
}

export interface FusionCapabilities {
  axes: string[];
  mergeMethods: string[];
}

export interface TextureCapabilities {
  operations: TextureOperationCapability[];
}

export interface TextureOperationCapability {
  key: string;
  label: string;
  options: TexturePatternCapability[];
}

export interface TexturePatternCapability {
  label: string;
  type: string;
}

export interface NavigationCapabilities {
  tabs: NavigationTabCapability[];
}

export interface NavigationTabCapability {
  id: string;
  label: string;
  subTabs: NavigationSubTabCapability[];
}

export interface NavigationSubTabCapability {
  id: string;
  label: string;
}
