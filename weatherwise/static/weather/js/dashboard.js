// ============================================================
// WeatherWise – PREMIUM Dashboard JS
// Dynamic animations, smooth interactions, real-time effects
// ============================================================

document.addEventListener('DOMContentLoaded', function () {
    console.log('🌤️ WeatherWise Dashboard Loaded');

    const safeUnits = typeof units !== 'undefined' ? units : 'metric';
    const safeForecast = (typeof forecastData !== 'undefined' && forecastData) ? forecastData : { list: [] };
    const safeCityName = (typeof cityName === 'string' && cityName.trim())
        ? cityName.trim()
        : (safeForecast.city && safeForecast.city.name ? safeForecast.city.name : '');

    // ── Smooth Scroll & Reveal Animation ────────────────────────
    const revealElements = document.querySelectorAll('.reveal-up');
    const observerOptions = {
        threshold: 0.1,
        rootMargin: '0px 0px -50px 0px'
    };

    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('reveal-visible');
                observer.unobserve(entry.target);
            }
        });
    }, observerOptions);

    revealElements.forEach(el => observer.observe(el));

    // ── Navigation Scroll Effect ────────────────────────────────
    const nav = document.querySelector('.weather-nav');
    window.addEventListener('scroll', () => {
        if (window.scrollY > 50) {
            nav?.classList.add('weather-nav--scrolled');
        } else {
            nav?.classList.remove('weather-nav--scrolled');
        }
    });

    // ── Live Clock ──────────────────────────────────────────────
    const clockEl = document.getElementById('datetime-display') || document.getElementById('datetime-display-dash');
    if (clockEl) {
        function updateClock() {
            const now = new Date();
            clockEl.textContent = now.toLocaleString('en-US', {
                weekday: 'short', day: 'numeric', month: 'short',
                hour: '2-digit', minute: '2-digit'
            });
        }
        updateClock();
        setInterval(updateClock, 1000);
    }

    // ── Wind Compass Animation ──────────────────────────────────
    const arrow = document.getElementById('compassArrow');
    if (arrow && typeof windDeg !== 'undefined') {
        setTimeout(() => {
            arrow.style.transition = 'transform 2s cubic-bezier(0.34, 1.56, 0.64, 1)';
            arrow.style.transform = `rotate(${windDeg}deg)`;
        }, 300);
    }

    // ── Temperature Chart ───────────────────────────────────────
    const chartCanvas = document.getElementById('tempChart');
    if (chartCanvas && typeof Chart !== 'undefined' && !Chart.getChart(chartCanvas) && Array.isArray(safeForecast.list) && safeForecast.list.length) {
        const parent = chartCanvas.parentElement;
        if (parent && !parent.style.height) {
            parent.style.height = '300px';
        }

        const ctx = chartCanvas.getContext('2d');

        // Build labels & data
        const dailyData = {};
        safeForecast.list.forEach(item => {
            const date = item.dt_txt.split(' ')[0];
            if (!dailyData[date] && item.dt_txt.includes('12:00:00')) {
                dailyData[date] = item.main.temp;
            }
        });

        // Fallback: if noon slots are missing, use first entry per day.
        if (!Object.keys(dailyData).length) {
            safeForecast.list.forEach(item => {
                const date = item.dt_txt.split(' ')[0];
                if (!dailyData[date] && item.main && typeof item.main.temp === 'number') {
                    dailyData[date] = item.main.temp;
                }
            });
        }

        const labels = [], temps = [];
        Object.entries(dailyData).forEach(([date, temp]) => {
            // Format: "Mon 14"
            const d = new Date(date);
            labels.push(d.toLocaleDateString('en-US', { weekday: 'short', day: 'numeric' }));
            temps.push(Math.round(temp));
        });

        // Gradient fill
        const gradient = ctx.createLinearGradient(0, 0, 0, 240);
        gradient.addColorStop(0,   'rgba(56, 189, 248, 0.45)');
        gradient.addColorStop(0.6, 'rgba(129, 140, 248, 0.15)');
        gradient.addColorStop(1,   'rgba(56, 189, 248, 0.0)');

        new Chart(ctx, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    label: `Temperature (°${safeUnits === 'metric' ? 'C' : 'F'})`,
                    data: temps,
                    borderColor: '#38bdf8',
                    backgroundColor: gradient,
                    pointBackgroundColor: '#fff',
                    pointBorderColor: '#38bdf8',
                    pointBorderWidth: 2,
                    pointRadius: 6,
                    pointHoverRadius: 9,
                    borderWidth: 2.5,
                    tension: 0.42,
                    fill: true
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: {
                        labels: { color: '#a8c4e0', font: { family: 'Inter', size: 12 } }
                    },
                    tooltip: {
                        backgroundColor: 'rgba(10, 25, 55, 0.9)',
                        borderColor: 'rgba(56,189,248,0.3)',
                        borderWidth: 1,
                        titleColor: '#38bdf8',
                        bodyColor: '#f1f8ff',
                        padding: 12,
                        cornerRadius: 10
                    }
                },
                scales: {
                    x: {
                        ticks: { color: '#6b8aaa', font: { family: 'Inter', size: 11 } },
                        grid: { color: 'rgba(56,189,248,0.06)' }
                    },
                    y: {
                        ticks: {
                            color: '#6b8aaa',
                            font: { family: 'Inter', size: 11 },
                            callback: v => `${v}°`
                        },
                        grid: { color: 'rgba(56,189,248,0.06)' },
                        beginAtZero: false
                    }
                }
            }
        });
    }

    // ── Leaflet Map (CartoDB Dark Matter) ─────────────────────
    const mapEl = document.getElementById('weatherMap');
    if (mapEl && typeof L !== 'undefined' && !mapEl._leaflet_id) {
        const map = L.map('weatherMap', { zoomControl: true }).setView([20, 0], 2);

        L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/">CARTO</a>',
            subdomains: 'abcd',
            maxZoom: 19
        }).addTo(map);

        setTimeout(() => map.invalidateSize(), 200);

        // Custom pin icon
        const weatherIcon = L.divIcon({
            html: `<div style="
                width:38px;height:38px;
                background:linear-gradient(135deg,#38bdf8,#818cf8);
                border-radius:50% 50% 50% 0;
                transform:rotate(-45deg);
                border:3px solid #fff;
                box-shadow:0 4px 14px rgba(56,189,248,0.6);">
            </div>`,
            iconSize: [38, 38],
            iconAnchor: [19, 38],
            className: ''
        });

        if (safeCityName) {
            fetch(`https://nominatim.openstreetmap.org/search?q=${encodeURIComponent(safeCityName)}&format=json&limit=1`)
                .then(r => r.json())
                .then(data => {
                    if (data.length > 0) {
                        const lat = parseFloat(data[0].lat);
                        const lon = parseFloat(data[0].lon);
                        map.setView([lat, lon], 11);
                        L.marker([lat, lon], { icon: weatherIcon })
                            .addTo(map)
                            .bindPopup(`<b style="font-size:1rem;">${safeCityName}</b><br>
                                <small style="color:#38bdf8;">Weather data loaded</small>`)
                            .openPopup();
                    }
                })
                .catch(() => map.setView([20, 0], 2));
        }
    }

});