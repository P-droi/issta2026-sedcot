#include <stdio.h>

int sum[501][501];

int main(void) {
    int n, m, q;
    int l[200001], r[200001];

    scanf("%d%d%d", &n, &m, &q);
    for (int i = 1; i <= m; i++)
        scanf("%d%d", &l[i], &r[i]);

    for (int i = 1; i <= m; i++)
        for (int k = r[i]; k <= n; k++)
            sum[l[i]][k]++;

    for (int j = 0; j < q; j++) {
        int pp, qq;
        int count;
        scanf("%d%d", &pp, &qq);
        count = 0;
        for (int k = pp; k <= qq; k++)
            count += sum[k][qq];
        printf("%d\n", count);
    }

    return 0;
}
