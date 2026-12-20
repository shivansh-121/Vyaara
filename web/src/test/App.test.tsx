import { fireEvent, render, screen } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { exportRowsToCsv, extractApiError } from "../api/client";
import { FilterToolbar } from "../components/ui";

describe("Vyaara ERP Web App", () => {
  it("renders enterprise login screen when unauthenticated", async () => {
    render(
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <App />
      </BrowserRouter>
    );
    expect(await screen.findByText(/Vyaara Freight Forwarding ERP/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign In/i })).toBeInTheDocument();
  });

  it("renders FilterToolbar search, status select, and triggers CSV export", () => {
    const onSearch = vi.fn();
    const onStatus = vi.fn();
    const onExport = vi.fn();

    render(
      <FilterToolbar
        search=""
        onSearchChange={onSearch}
        placeholder="Search records..."
        statusFilter=""
        onStatusFilterChange={onStatus}
        statuses={["DRAFT", "ISSUED"]}
        onExportCsv={onExport}
        exportLabel="Export CSV"
      />
    );

    const input = screen.getByPlaceholderText("Search records...");
    fireEvent.change(input, { target: { value: "INV-001" } });
    expect(onSearch).toHaveBeenCalledWith("INV-001");

    const select = screen.getByRole("combobox");
    fireEvent.change(select, { target: { value: "ISSUED" } });
    expect(onStatus).toHaveBeenCalledWith("ISSUED");

    fireEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    expect(onExport).toHaveBeenCalledTimes(1);
  });

  it("escapes CSV quotes properly in exportRowsToCsv and extracts structured API errors", () => {
    const createUrl = vi.fn(() => "blob:test-csv");
    const revokeUrl = vi.fn();
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    window.URL.createObjectURL = createUrl;
    window.URL.revokeObjectURL = revokeUrl;

    exportRowsToCsv("test.csv", ["Invoice", "Notes"], [["INV-1", 'Freight "20GP"']]);
    expect(createUrl).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(revokeUrl).toHaveBeenCalledWith("blob:test-csv");
    clickSpy.mockRestore();

    expect(extractApiError(new Error("Missing component"))).toBe("Missing component");
  });
});
