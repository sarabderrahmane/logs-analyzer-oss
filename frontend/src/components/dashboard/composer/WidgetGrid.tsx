"use client";

/**
 * F5-10 — Grille des widgets actifs, triable via @dnd-kit/sortable.
 *
 * Chaque carte expose un handle de drag (icône) + un bouton remove.
 * Le rendu du composant viz est dynamique (`getWidget(widgetId).Component`).
 */
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  rectSortingStrategy,
  sortableKeyboardCoordinates,
  useSortable,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";

import { cn } from "@/lib/cn";
import {
  SIZE_TO_COL_SPAN,
  getWidget,
} from "@/lib/dashboard/widgets";
import type { WidgetInstance } from "@/lib/dashboard/persistence";

interface WidgetGridProps {
  sessionId: string;
  widgets: WidgetInstance[];
  onChange: (widgets: WidgetInstance[]) => void;
}

export function WidgetGrid({ sessionId, widgets, onChange }: WidgetGridProps) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    }),
  );

  function handleDragEnd(event: DragEndEvent) {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = widgets.findIndex((w) => w.instanceId === active.id);
    const newIndex = widgets.findIndex((w) => w.instanceId === over.id);
    if (oldIndex < 0 || newIndex < 0) return;
    onChange(arrayMove(widgets, oldIndex, newIndex));
  }

  function handleRemove(instanceId: string) {
    onChange(widgets.filter((w) => w.instanceId !== instanceId));
  }

  if (widgets.length === 0) {
    return (
      <div
        className="rounded-xl border border-dashed border-line bg-bg-2 p-10 text-center"
        data-testid="dashboard-empty"
      >
        <p className="text-[13px] text-text-3">
          Aucun widget pour le moment. Ajoute ton premier widget depuis la
          bibliothèque.
        </p>
      </div>
    );
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={handleDragEnd}
    >
      <SortableContext
        items={widgets.map((w) => w.instanceId)}
        strategy={rectSortingStrategy}
      >
        <div className="grid grid-cols-12 gap-4">
          {widgets.map((w) => (
            <SortableWidget
              key={w.instanceId}
              instance={w}
              sessionId={sessionId}
              onRemove={() => handleRemove(w.instanceId)}
            />
          ))}
        </div>
      </SortableContext>
    </DndContext>
  );
}

interface SortableWidgetProps {
  instance: WidgetInstance;
  sessionId: string;
  onRemove: () => void;
}

function SortableWidget({ instance, sessionId, onRemove }: SortableWidgetProps) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: instance.instanceId });

  const def = getWidget(instance.widgetId);
  const span = def
    ? SIZE_TO_COL_SPAN[def.defaultSize]
    : SIZE_TO_COL_SPAN.md;

  const style: React.CSSProperties = {
    transform: CSS.Transform.toString(transform),
    transition,
  };

  if (!def) {
    return (
      <div ref={setNodeRef} style={style} className={cn(span)}>
        <div className="rounded-xl border border-line bg-bg-2 p-4 text-[12px] text-text-3">
          Widget inconnu : {instance.widgetId}
          <button
            type="button"
            onClick={onRemove}
            className="ml-3 text-red hover:underline"
          >
            retirer
          </button>
        </div>
      </div>
    );
  }

  const Component = def.Component;

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={cn(
        span,
        isDragging && "z-10 opacity-60 shadow-[0_8px_24px_rgba(16,24,40,0.14)]",
      )}
      data-testid={`widget-${instance.instanceId}`}
    >
      <article className="rounded-xl border border-line bg-bg-2">
        <header className="flex items-center justify-between border-b border-line px-4 py-2">
          <button
            type="button"
            className="cursor-grab text-text-3 hover:text-text-2 active:cursor-grabbing"
            aria-label={`Déplacer le widget ${def.title}`}
            {...attributes}
            {...listeners}
          >
            <DragHandleIcon />
          </button>
          <span className="text-[12px] font-semibold text-text-2">
            {def.title}
          </span>
          <button
            type="button"
            onClick={onRemove}
            className="text-text-3 hover:text-red"
            aria-label={`Retirer ${def.title}`}
          >
            <CloseIcon />
          </button>
        </header>
        <div className="p-4">
          <Component sessionId={sessionId} />
        </div>
      </article>
    </div>
  );
}

function DragHandleIcon() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 14 14"
      fill="currentColor"
      aria-hidden="true"
    >
      <circle cx="4" cy="3" r="1.2" />
      <circle cx="4" cy="7" r="1.2" />
      <circle cx="4" cy="11" r="1.2" />
      <circle cx="10" cy="3" r="1.2" />
      <circle cx="10" cy="7" r="1.2" />
      <circle cx="10" cy="11" r="1.2" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg
      width="12"
      height="12"
      viewBox="0 0 12 12"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d="M2 2 L10 10 M10 2 L2 10" />
    </svg>
  );
}
