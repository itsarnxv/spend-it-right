import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { UnpaidReviews } from "../../src/TrustPassport";

afterEach(cleanup);

it("keeps promotional and unlabeled records out of the unpaid section", () => {
  const invalid = JSON.parse(
    '[{"is_paid_promotion":true,"strengths":"Sponsored"},{"strengths":"Unknown"}]',
  );
  render(<UnpaidReviews reviews={invalid} />);
  expect(screen.getByText(/No unpaid sample reviews/)).toBeTruthy();
  expect(screen.queryByText("Sponsored")).toBeNull();
  expect(screen.queryByText("Unknown")).toBeNull();
});
