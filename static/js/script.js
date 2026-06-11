// Survexa God-Tier Interaction System

document.addEventListener('DOMContentLoaded', () => {
    // Inject the God-tier form loader overlay (Genuine Load only)
    if (!document.getElementById('form-loader-overlay')) {
        const overlay = document.createElement('div');
        overlay.id = 'form-loader-overlay';
        overlay.innerHTML = `
            <div class="brand-spinner"></div>
            <p style="margin-top: 15px; font-weight: 600; letter-spacing: 1px;">Processing Request...</p>
        `;
        document.body.appendChild(overlay);
    }

    // Inject the top loading bar (NProgress style)
    if (!document.getElementById('top-progress-bar')) {
        const bar = document.createElement('div');
        bar.id = 'top-progress-bar';
        document.body.appendChild(bar);
    }

    const progressBar = document.getElementById('top-progress-bar');
    const formOverlay = document.getElementById('form-loader-overlay');

    // Genuine Page Navigation Loading Bar
    document.querySelectorAll('a').forEach(anchor => {
        anchor.addEventListener('click', (e) => {
            const href = anchor.getAttribute('href');
            // If it's a valid navigation action, not an anchor/hash
            if (href && !href.startsWith('#') && !anchor.classList.contains('dropdown-toggle')) {
                // start progress
                progressBar.style.width = '30%';
                setTimeout(() => { progressBar.style.width = '70%'; }, 100);
            }
        });
    });

    // Genuine Form Submission Loader -> overlay
    document.querySelectorAll('form').forEach(form => {
        form.addEventListener('submit', () => {
            formOverlay.style.display = 'flex';
        });
    });

    // Animate loader to 100% on actual window unload (when page turns)
    window.addEventListener('beforeunload', () => {
        if (progressBar) {
            progressBar.style.width = '100%';
            progressBar.style.opacity = '1';
        }
    });

    // Reset it when loaded (if cached layout state restores)
    window.addEventListener('pageshow', () => {
        if (formOverlay) formOverlay.style.display = 'none';
        if (progressBar) {
            progressBar.style.width = '0%';
        }
    });
});
