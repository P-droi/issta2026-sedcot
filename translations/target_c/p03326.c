/* Coached by rainboy */
#include <stdio.h>
#include <stdlib.h>

#define N 1000

long long xx[N], yy[N], zz[N], ww[N];

int compare(const void *a, const void *b) {
	int i = *(int *) a;
	int j = *(int *) b;

	return ww[i] == ww[j] ? 0 : ww[i] > ww[j] ? -1 : 1;
}

int main() {
	static int ii[N];
	int n, m, i, b;
	long long a, ans;

	scanf("%d%d", &n, &m);
	for (i = 0; i < n; i++)
		scanf("%lld%lld%lld", &xx[i], &yy[i], &zz[i]);
	ans = 0;
	for (b = 0; b < 8; b++) {
		for (i = 0; i < n; i++) {
			ww[i] = (b & 1 ? -xx[i] : xx[i]) + (b & 2 ? -yy[i] : yy[i]) + (b & 4 ? -zz[i] : zz[i]);
			ii[i] = i;
		}
		qsort(ii, n, sizeof *ii, compare);
		a = 0;
		for (i = 0; i < m; i++)
			a += ww[ii[i]];
		if (ans < a)
			ans = a;
	}
	printf("%lld\n", ans);
	return 0;
}
