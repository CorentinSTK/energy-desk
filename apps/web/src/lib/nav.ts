/** The site's sections, shared by the header (client) and the footer (server). */

export interface NavItem {
  href: string;
  label: string;
}

export const MARKETS: NavItem[] = [
  { href: "/markets/gas", label: "Gas" },
  { href: "/markets/lng", label: "LNG" },
  { href: "/markets/power", label: "Power" },
  { href: "/markets/crude", label: "Crude" },
  { href: "/markets/products", label: "Products" },
  { href: "/markets/lpg", label: "LPG" },
  { href: "/markets/freight", label: "Freight" },
];

export const TOOLS: NavItem[] = [
  { href: "/today", label: "Today" },
  { href: "/outlook", label: "Weather" },
  { href: "/research", label: "Research" },
  { href: "/forecasts", label: "Forecasts" },
  { href: "/data", label: "Data" },
];
