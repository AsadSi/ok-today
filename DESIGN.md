# OK Today: design rules

Calm and friendly: sage in light mode, forest in dark mode. One thing to do per screen. Follow these on every screen.

## Colour
Tokens live in `mobile/constants/theme.ts`, in a light and a dark set. Never write a hex value in a screen.

| Token | Use |
|---|---|
| `bg` | screen background (off-white / near-black) |
| `card` | grouped content |
| `text`, `muted` | primary and secondary text, both AA on `bg` and `card` |
| `accent` | green: the I'm OK button, primary buttons, selected state |
| `amber` | only when a check-in is late (grace, or contacts have been told) |
| `red` | only the contact's alert screen (phase 3) and destructive confirmations |

State is never shown by colour alone: the words change too.

## Type
- System font. Use `<T>` from `components/ui.tsx`, never a bare `<Text>`: it applies the "large text" setting on top of the phone's dynamic type.
- Variants: `title` 28/700, `heading` 20/600, `body` 17/400, `small` 15/400.
- Never set a fixed height on something that contains text.

## Layout
- Screen padding 20, gap between blocks 16, card radius 20, buttons are full pills.
- Content is at most 480 wide and centred. Every screen scrolls, so large text never clips.
- Touch targets are at least 48 pt.

## Home
- The I'm OK button is the only big thing on the screen: a circle, 240 pt.
- It only shows success after the server has confirmed the check-in. A failed tap says so in words and stays tappable.

## Motion
- One gentle scale + fade for the check-in confirmation. Nothing loops. Off when the phone asks for reduced motion.

## Words
- Short, warm, plain. No exclamation marks in errors. No health claims.
- Every string is in `mobile/i18n/en.ts` and `da.ts`.

## Accessibility
- Every pressable has `accessibilityRole` and a label. Status changes use a live region.
