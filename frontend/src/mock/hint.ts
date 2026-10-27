// The move recorded in the mock fixture, offered as a one-click suggestion in demo mode.
// Always null in the real app.
let move: string | null = null

export function mockMove(): string | null {
  return move
}

export function setMockMove(text: string | null): void {
  move = text
}
