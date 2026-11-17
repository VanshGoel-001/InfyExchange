import {
  Backpack,
  Bike,
  BookOpen,
  Cookie,
  Dumbbell,
  Gamepad2,
  Gem,
  Headphones,
  Laptop,
  Luggage,
  Music,
  Package,
  PenLine,
  Shirt,
  Smartphone,
  Tag,
  Trophy,
  Watch,
} from 'lucide-react';

// The line icons a category can use. The API stores the key; an admin picks from this list (never free text,
// never emoji). Keep in step with ICON_KEYS in backend/app/schemas/category.py.
export const ICONS = {
  trophy: Trophy,
  laptop: Laptop,
  gem: Gem,
  shirt: Shirt,
  cookie: Cookie,
  book: BookOpen,
  package: Package,
  dumbbell: Dumbbell,
  headphones: Headphones,
  smartphone: Smartphone,
  watch: Watch,
  backpack: Backpack,
  music: Music,
  bike: Bike,
  gamepad: Gamepad2,
  pen: PenLine,
  luggage: Luggage,
  tag: Tag,
};

export const ICON_KEYS = Object.keys(ICONS);
export const iconComponent = (key) => ICONS[key] ?? Package;
