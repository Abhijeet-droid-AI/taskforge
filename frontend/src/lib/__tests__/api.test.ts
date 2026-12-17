import { describe, expect, it } from "vitest";

import { ApiError, getErrorMessage, shouldRetry } from "@/lib/api";
import { loginSchema, registerSchema, taskFormSchema } from "@/lib/schemas";

describe("API error helpers", () => {
  it("returns the clean detail message for validation errors", () => {
    const error = new ApiError(422, "validation_failed", "The request contains invalid data.", [
      { field: "name", message: "Value error, Name must not be blank." },
    ]);

    expect(getErrorMessage(error)).toBe("Name must not be blank.");
  });

  it("returns the error message when there are no details", () => {
    const error = new ApiError(409, "conflict", "The user is already a member of this project.");
    expect(getErrorMessage(error)).toBe("The user is already a member of this project.");
  });

  it("retries network errors once and does not retry client errors", () => {
    expect(shouldRetry(0, new ApiError(0, "network_error", "Offline"))).toBe(true);
    expect(shouldRetry(1, new ApiError(0, "network_error", "Offline"))).toBe(false);
    expect(shouldRetry(0, new ApiError(403, "permission_denied", "Denied"))).toBe(false);
    expect(shouldRetry(0, new ApiError(500, "internal_error", "Server error"))).toBe(true);
  });
});

describe("form schemas", () => {
  it("rejects invalid login input", () => {
    const result = loginSchema.safeParse({ email: "not-an-email", password: "" });
    expect(result.success).toBe(false);
  });

  it("enforces the password minimum on register", () => {
    const result = registerSchema.safeParse({
      name: "Ada Lovelace",
      email: "ada@example.com",
      password: "short",
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues[0].message).toBe("Password must be at least 8 characters.");
    }
  });

  it("accepts a valid task form and rejects a bad due date", () => {
    const valid = taskFormSchema.safeParse({
      title: "Build login page",
      description: "Add form validation.",
      assignee_id: "",
      priority: "high",
      due_date: "2026-12-31",
    });
    expect(valid.success).toBe(true);

    const invalid = taskFormSchema.safeParse({
      title: "Build login page",
      description: "",
      assignee_id: "",
      priority: "urgent",
      due_date: "tomorrow",
    });
    expect(invalid.success).toBe(false);
  });
});
