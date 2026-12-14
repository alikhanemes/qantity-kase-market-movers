// Read-only collection from KASE's rendered public pages in the browser session.
// Supply the selected tab's documented Playwright handle to each function.
const kaseTabs = {
  shares: ["Stocks", "last_trade"],
  receipts: ["GDR/ADR", "last_trade"],
  global: ["KASE Global", "last_trade"],
  funds: ["Securities of Investment Funds", "last_trade"],
  corporate_bonds: ["Bonds", "clean_last_trade"],
  government_bonds: ["Government securities", "clean_last_trade"],
  ifo: ["IFO securities", "clean_last_trade"],
  spot: ["Spot", "spot_last_trade"],
  futures: ["Derivatives", "contract_last_trade"],
  repo: ["Repo", "financing_context"],
  swap: ["Swap", "financing_context"],
};

async function collectKaseCalendar(tab, day) {
  const showMonth = async () => tab.playwright.evaluate(() => {
    const visible = element => element.getClientRects().length > 0;
    const fields = [...document.querySelectorAll('[role="combobox"]')].filter(visible);
    const label = name => fields.find(e => e.getAttribute("aria-label") === name)?.innerText.trim();
    const weeks = [...document.querySelectorAll(".weeks")].find(visible);
    if (!weeks) throw new Error("KASE calendar grid unavailable");
    const values = [...weeks.querySelectorAll(".date")].filter(e =>
      !e.classList.contains("previous-month") && !e.classList.contains("next-month"));
    if (!values.every(e => e.classList.contains("current-month") || e.classList.contains("weekend"))) {
      throw new Error("KASE calendar open/closed markers changed");
    }
    return { month: label("Month"), year: label("Year"), days: values.map(e => [
      Number(e.textContent.trim()), !e.classList.contains("weekend"),
    ]) };
  });
  function dates(observation, year, month) {
    const expected = new Intl.DateTimeFormat("en", { month: "long", timeZone: "UTC" })
      .format(new Date(Date.UTC(year, month - 1, 1)));
    const length = new Date(Date.UTC(year, month, 0)).getUTCDate();
    if (observation.month !== expected || observation.year !== String(year)
        || observation.days.length !== length || observation.days.some(([n], i) => n !== i + 1)) {
      throw new Error("KASE calendar did not render the requested complete month");
    }
    return observation.days.map(([n, is_work]) => ({
      date0: [year, String(month).padStart(2, "0"), String(n).padStart(2, "0")].join("-"), is_work,
    }));
  }
  const [year, month] = day.split("-").map(Number);
  const current = dates(await showMonth(), year, month);
  let rows = current;
  if (!current.some(row => row.date0 < day && row.is_work)) {
    await tab.playwright.getByRole("button", { name: "Previous month", exact: true }).click();
    const previous = new Date(Date.UTC(year, month - 2, 1));
    rows = [...dates(await showMonth(), previous.getUTCFullYear(), previous.getUTCMonth() + 1), ...current];
  }
  return { source_url: await tab.url(), retrieved_at: new Date().toISOString(), rows };
}

async function collectKaseMarket(tab, key) {
  const [name, basis] = kaseTabs[key];
  const control = tab.playwright.getByRole("tab", { name, exact: true });
  await control.click();
  if (await control.getAttribute("aria-selected") !== "true") {
    throw new Error("KASE results tab did not switch");
  }
  if (basis === "clean_last_trade") {
    const price = tab.playwright.getByRole("radio", { name: "Clean price", exact: true });
    if (await price.getAttribute("aria-checked") !== "true") await price.click();
    if (await price.getAttribute("aria-checked") !== "true") throw new Error("Clean-price view unverified");
  }
  const data = await tab.playwright.evaluate(({ basis }) => {
    const caption = document.body.innerText.match(/Trading Results for\s+(\d{2})\.(\d{2})\.(\d{4})/i);
    const tables = [...document.querySelectorAll("table")].filter(t => t.getClientRects().length);
    if (!caption || tables.length !== 1) throw new Error("Expected one dated KASE results table");
    const date = [caption[3], caption[2], caption[1]].join("-");
    const table = tables[0];
    if (/^There were no deals and bids\.?$/i.test(table.innerText.trim())) {
      return { date, rows: [], row_count: 0, no_deals: true };
    }
    const cells = row => [...row.cells].map(cell => cell.innerText.trim());
    const headers = [...(table.tHead?.rows ?? [])].map(cells);
    const raw = [...table.tBodies].flatMap(body => [...body.rows]).map(cells)
      .filter(row => row[0] && row[0].toLowerCase() !== "total");
    function indexes(fields) {
      if (!headers.length || fields.some(([row, text]) => !headers[row]?.includes(text))) {
        throw new Error("Unexpected KASE trade table headings");
      }
      return fields.map(([row, text]) => headers[row].indexOf(text));
    }
    const first = text => (text || "").split("\n")[0];
    let rows;
    if (basis === "financing_context") {
      rows = raw;
    } else if (basis === "spot_last_trade") {
      const fields = [[0, "Instruments"], [0, "Rate, quotation currency per currency unit"],
        [0, "Deals"], [1, "Last"], [1, "Weighted average"]];
      indexes(fields);
      if (headers[0][0] !== "Instruments" || headers[1][2] !== "Last" || headers[1][3] !== "Weighted average") {
        throw new Error("Unexpected spot trade table layout");
      }
      rows = raw.map(row => [row[0], "SPOT", first(row[3]), first(row[4]), row[6], null]);
    } else if (basis === "contract_last_trade") {
      indexes([[0, "Instruments"], [0, "Settlement price"], [0, "Volume, mln KZT"],
        [0, "Number of deals"], [1, "Last"]]);
      if (headers[0][0] !== "Instruments" || headers[0][1] !== "Settlement price"
          || headers[1][2] !== "Last") throw new Error("Unexpected derivative trade table layout");
      rows = raw.map(row => [row[0], "FUTURES", first(row[4]), null, row[6], first(row[5])]);
    } else {
      const columns = indexes(["Ticker", "Mode", "Last", "VWAP", "Deals", "Volume, mln KZT"]
        .map(label => [0, label]));
      rows = raw.map(row => columns.map(i => first(row[i])));
    }
    return { date, headers, rows, row_count: raw.length };
  }, { basis });
  return { ...data, source_url: await tab.url(), tab: name, basis, retrieved_at: new Date().toISOString() };
}

async function collectKaseMarkets(tab) {
  const tables = {};
  for (const key of Object.keys(kaseTabs)) {
    try {
      tables[key] = await collectKaseMarket(tab, key);
    } catch (error) {
      tables[key] = { error: String(error.message || error) };
    }
  }
  return tables;
}
