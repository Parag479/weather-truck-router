import { useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { geocodePlaces } from "../utils/api";

export default function LocationInput({
  id,
  label,
  placeholder,
  value,
  onChange,
}) {
  const [text, setText] = useState(value?.label || "");
  const [suggestions, setSuggestions] = useState([]);
  const [isOpen, setIsOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef(null);
  const skipNextFetchRef = useRef(false);

  useEffect(() => {
    setText(value?.label || "");
  }, [value?.label]);

  useEffect(() => {
    const handleOutsideClick = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  useEffect(() => {
    const trimmed = text.trim();
    if (skipNextFetchRef.current) {
      skipNextFetchRef.current = false;
      return;
    }
    if (trimmed.length < 2) {
      setSuggestions([]);
      setIsOpen(false);
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const results = await geocodePlaces(trimmed, controller.signal);
        setSuggestions(results);
        setIsOpen(results.length > 0);
      } catch (err) {
        if (err.name !== "AbortError") {
          setSuggestions([]);
          setIsOpen(false);
        }
      } finally {
        setLoading(false);
      }
    }, 300);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [text]);

  const handleInputChange = (e) => {
    const nextText = e.target.value;
    setText(nextText);
    onChange({ label: nextText, lat: null, lon: null });
  };

  const handleSelect = (item) => {
    skipNextFetchRef.current = true;
    setText(item.label);
    setSuggestions([]);
    setIsOpen(false);
    onChange({
      label: item.label,
      lat: item.lat,
      lon: item.lon,
    });
  };

  return (
    <div className="field-group" ref={containerRef}>
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <div className="autocomplete-wrap">
        <MapPin className="input-icon" size={16} />
        <input
          id={id}
          type="text"
          className="text-input has-icon"
          placeholder={placeholder}
          value={text}
          onChange={handleInputChange}
          onFocus={() => suggestions.length > 0 && setIsOpen(true)}
          autoComplete="off"
          required
        />
        {loading && <span className="input-spinner" aria-hidden="true" />}
        {isOpen && suggestions.length > 0 && (
          <ul className="autocomplete-menu" role="listbox">
            {suggestions.map((item, idx) => (
              <li key={`${item.lat}-${item.lon}-${idx}`}>
                <button
                  type="button"
                  className="autocomplete-item"
                  onClick={() => handleSelect(item)}
                >
                  <span className="autocomplete-title">{item.label}</span>
                  <span className="autocomplete-coords">
                    {item.lat.toFixed(3)}, {item.lon.toFixed(3)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
