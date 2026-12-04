export function readOrderCreated(event) {
  if (event.version !== 1) throw new Error(`unsupported version ${event.version}`);
  return { orderId: event.payload.orderId, total: event.payload.total };
}
