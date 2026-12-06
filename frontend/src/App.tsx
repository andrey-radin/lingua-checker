import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { AppShell, Text } from "@mantine/core";
import HomePage from "./pages/HomePage";
import ScanPage from "./pages/ScanPage";
import TextPage from "./pages/TextPage";
import ExceptionsPage from "./pages/ExceptionsPage";
import DictionariesPage from "./pages/DictionariesPage";

const nav = [
  { to: "/", label: "Сканирование сайтов" },
  { to: "/text", label: "Проверка текста" },
  { to: "/dictionaries", label: "Словари" },
  { to: "/exceptions", label: "Исключения" },
];

export default function App() {
  return (
    <BrowserRouter>
      <AppShell navbar={{ width: 220, breakpoint: "sm" }} padding="md">
        <AppShell.Navbar p="md">
          <Text fw={700} size="lg" mb="md">LinguaChecker</Text>
          {nav.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"}
              style={({ isActive }) => ({
                display: "block", padding: "8px 12px", borderRadius: 8, marginBottom: 4,
                background: isActive ? "var(--mantine-color-blue-light)" : "transparent",
                color: isActive ? "var(--mantine-color-blue-light-color)" : undefined,
                textDecoration: "none",
              })}>
              {n.label}
            </NavLink>
          ))}
          <Text size="xs" c="dimmed" mt="xl">
            ФЗ-168 · ст. 10.1 ЗоЗПП · 38-ФЗ
          </Text>
        </AppShell.Navbar>
        <AppShell.Main>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/scan/:id" element={<ScanPage />} />
            <Route path="/text" element={<TextPage />} />
            <Route path="/dictionaries" element={<DictionariesPage />} />
            <Route path="/exceptions" element={<ExceptionsPage />} />
          </Routes>
        </AppShell.Main>
      </AppShell>
    </BrowserRouter>
  );
}
