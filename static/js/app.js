document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.flash').forEach(el => {
        setTimeout(() => {
            el.style.transition = 'opacity .3s ease, transform .3s ease';
            el.style.opacity = '0';
            el.style.transform = 'translateY(-8px)';
            setTimeout(() => el.remove(), 300);
        }, 3500);
    });

    document.querySelectorAll('.modal').forEach(modal => {
        let startY = 0;
        const content = modal.querySelector('.modal-content');
        if (!content) return;

        content.addEventListener('touchstart', e => {
            if (content.scrollTop <= 0) startY = e.touches[0].clientY;
        }, {passive: true});

        content.addEventListener('touchmove', e => {
            if (content.scrollTop <= 0) {
                const dy = e.touches[0].clientY - startY;
                if (dy > 60) modal.classList.remove('show');
            }
        }, {passive: true});
    });

    const observer = new IntersectionObserver(entries => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.style.opacity = '1';
                entry.target.style.transform = 'translateY(0)';
            }
        });
    }, {threshold: 0.1, rootMargin: '0px 0px -20px 0px'});

    document.querySelectorAll('.stat-card, .customer-card, .card').forEach(el => {
        el.style.opacity = '0';
        el.style.transform = 'translateY(8px)';
        el.style.transition = 'opacity .4s ease, transform .4s ease';
        observer.observe(el);
    });
});
