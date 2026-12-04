import { readOrderCreated } from "../src/consumer.js";

test("reads v1", () => expect(readOrderCreated({ version: 1, payload: {} }).orderId).toBe("o1"));
