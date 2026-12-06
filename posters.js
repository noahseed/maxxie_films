(() => {
    const catalogue = document.querySelector('[data-poster-batch]');
    if (!catalogue) return;
    let pending;
    const fetchPosters = () => pending ||= fetch(catalogue.dataset.posterBatch, {
        credentials: 'same-origin'
    }).then(response => {
        if (!response.ok) throw new Error('Affiches indisponibles');
        return response.json();
    });
    const load = async placeholder => {
        try {
            const posters = await fetchPosters();
            const jpeg = posters[placeholder.dataset.poster];
            if (typeof jpeg !== 'string') return;
            const image = new Image(500, 750);
            image.alt = '';
            image.decoding = 'async';
            image.onload = () => placeholder.replaceWith(image);
            image.src = 'data:image/jpeg;base64,' + jpeg;
        } catch { /* Conserver le texte de remplacement. */ }
    };
    const placeholders = catalogue.querySelectorAll('[data-poster]');
    if (!('IntersectionObserver' in window)) {
        placeholders.forEach(load);
        return;
    }
    const observer = new IntersectionObserver(entries => {
        entries.forEach(entry => {
            if (!entry.isIntersecting) return;
            observer.unobserve(entry.target);
            load(entry.target);
        });
    }, {rootMargin: '200px'});
    placeholders.forEach(placeholder => observer.observe(placeholder));
})();
