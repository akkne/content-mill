export type SubtitleStyle = {
  preset: string; color: string; accent: string; finish: "outline" | "shadow" | "depth";
  font_size: number; weight: number; italic: boolean; underline: boolean;
  letter_case: "original" | "upper" | "lower"; tracking: number; line_gap: number;
  alignment: "left" | "center" | "right"; placement: "scene" | "top" | "middle" | "bottom";
  fill_opacity: number; stroke_color: string; stroke_width: number | "auto"; stroke_opacity: number;
  stroke_position: "outer" | "center" | "inner"; depth_color: string;
  shadow: "auto" | "on" | "off"; shadow_color: string; shadow_opacity: number; shadow_angle: number;
  shadow_distance: number; shadow_blur: number; shadow_spread: number; depth_size: number;
  background: boolean; background_color: string; background_opacity: number; background_padding: number; background_radius: number;
};

export type SubtitlePreset = SubtitleStyle & { family: string };

export function presetStyle({ family, ...style }: SubtitlePreset): SubtitleStyle {
  void family;
  return style;
}
