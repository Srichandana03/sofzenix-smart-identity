/**
 * The physical card designs a customer can choose. Codes, colours and order mirror the print engine
 * (backend/app/services/client_designs.py; backend/tests/test_client_designs.py compares the two lists). Pictures are
 * made from the engine's own output: public/cards/<code>-front|back.webp (flat) and <code>.webp (studio render).
 */
export type CardDesign = {
  code: string; name: string; short: string; description: string; look: string;
  /** Face and lettering colours, for swatches. */
  face: string; ink: string;
  /** Customised colourways are shown together as one design. */
  custom?: boolean;
};

export const CARD_DESIGNS: CardDesign[] = [
  {
    code: "black_gold", name: "Signature Black & Gold", short: "Black & Gold", face: "#0b0b0c", ink: "#c9a961",
    description: "The Sofzenix original. Bold condensed lettering in gold on black, with your QR code drawn in the same gold.",
    look: "Black face, gold lettering, gold QR code",
  },
  {
    code: "luxury_black", name: "Luxury Black", short: "Luxury Black", face: "#0a0908", ink: "#efe7da",
    description: "Ivory serif lettering on deep black, underlined by one fine bronze line. Quiet and formal.",
    look: "Deep black face, ivory lettering, bronze line",
  },
  {
    code: "sleek_silver", name: "Sleek Silver", short: "Sleek Silver", face: "#c5c8cc", ink: "#17191c",
    description: "Crisp charcoal lettering on a cool silver-grey. Suits technical, architectural and studio work.",
    look: "Silver-grey face, charcoal lettering",
  },
  {
    code: "aura_white", name: "Aura White", short: "Aura White", face: "#faf8f4", ink: "#28150c",
    description: "Espresso serif lettering centred on warm white, with generous space around your name.",
    look: "Warm white face, espresso lettering",
  },
  {
    code: "royal_gold", name: "Royal Gold", short: "Royal Gold", face: "#cda751", ink: "#1d0f07",
    description: "Deep espresso lettering inside a fine frame on a rich gold tone. The most ceremonial of the set.",
    look: "Gold-toned face, espresso lettering, fine frame",
  },
  {
    code: "custom_espresso", name: "Customized Espresso", short: "Espresso", face: "#28150c", ink: "#f0e6d8", custom: true,
    description: "Modern lettering with a slim colour band on the left edge, in espresso.",
    look: "Espresso face, cream lettering, copper band",
  },
  {
    code: "custom_navy", name: "Customized Midnight Navy", short: "Midnight Navy", face: "#101b30", ink: "#eef1f6", custom: true,
    description: "Modern lettering with a slim colour band on the left edge, in midnight navy.",
    look: "Navy face, pale lettering, ice-blue band",
  },
  {
    code: "custom_forest", name: "Customized Forest Green", short: "Forest Green", face: "#12291f", ink: "#f0ede0", custom: true,
    description: "Modern lettering with a slim colour band on the left edge, in forest green.",
    look: "Forest green face, cream lettering, brass band",
  },
  {
    code: "custom_burgundy", name: "Customized Burgundy", short: "Burgundy", face: "#3d0f18", ink: "#f5e9e2", custom: true,
    description: "Modern lettering with a slim colour band on the left edge, in burgundy.",
    look: "Burgundy face, pale lettering, rose band",
  },
];

export const DEFAULT_DESIGN = "black_gold";
export const designByCode = (code: string | null | undefined): CardDesign =>
  CARD_DESIGNS.find((d) => d.code === (code || DEFAULT_DESIGN)) ?? CARD_DESIGNS[0];
export const CUSTOM_DESIGNS = CARD_DESIGNS.filter((d) => d.custom);

export const studioImage = (code: string) => `/cards/${code}.webp`;
export const flatImage = (code: string, side: "front" | "back") => `/cards/${code}-${side}.webp`;
