import React from 'react';
import type { WardrobeItem } from '@/lib/storage';

interface CollageGridProps {
  outfits: WardrobeItem[][];
  onSave: (items: WardrobeItem[], idx: number) => void;
  onLike: (idx: number) => void;
}

/**
 * Safe collage grid with fallback rendering
 */
const CollageGrid: React.FC<CollageGridProps> = ({ outfits, onSave, onLike }) => {
  // Safeguard against undefined or invalid data
  if (!outfits || outfits.length === 0) {
    return null;
  }

  const getLayoutClass = (itemCount: number) => {
    switch (itemCount) {
      case 1:
        return 'grid-cols-1';
      case 2:
        return 'grid-cols-2';
      case 3:
      case 4:
        return 'grid-cols-2';
      default:
        return 'grid-cols-3';
    }
  };

  return (
    <div className="space-y-4">
      {outfits.map((outfit, idx) => {
        // Safety checks for outfit data
        if (!outfit || !Array.isArray(outfit) || outfit.length === 0) {
          return null;
        }

        return (
          <div
            key={idx}
            className="relative bg-cream rounded-2xl shadow-soft p-4 border border-border/40"
          >
            {/* Outfit grid layout - auto balance based on item count */}
            <div
              className={`grid ${getLayoutClass(
                outfit.length
              )} gap-3 mb-4 auto-rows-max`}
            >
              {outfit.map((item) => {
                if (!item || !item.image) {
                  return (
                    <div
                      key={item?.id || 'placeholder'}
                      className="aspect-square rounded-lg bg-nude-soft border border-border/50 flex items-center justify-center"
                    >
                      <span className="font-body text-[10px] text-muted-foreground">
                        {item?.type || 'Item'}
                      </span>
                    </div>
                  );
                }

                return (
                  <img
                    key={item.id}
                    src={item.image}
                    alt={item.name || item.type}
                    className="w-full aspect-square object-cover rounded-lg border border-border/50 shadow-soft"
                  />
                );
              })}
            </div>

            {/* Item summary line */}
            <p className="font-body text-[10px] text-muted-foreground mb-2">
              {outfit.length} item{outfit.length !== 1 ? 's' : ''}
            </p>
          </div>
        );
      })}
    </div>
  );
};

export default CollageGrid;