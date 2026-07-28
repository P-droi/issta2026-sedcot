#include <stdio.h>

int main(void){
    int K, r, i, j;
    long long tmp_lun;
    long long lun[100000] = {1, 2, 3, 4, 5, 6, 7, 8, 9};
    i = 0;
    j = 9;//ルンルン数の個数
    
    scanf("%d", &K);
    while(j < K){
        r = lun[i] % 10;
        tmp_lun = 10 * lun[i] + r;
        if(r > 0) lun[j++] = tmp_lun - 1;
        lun[j++] = tmp_lun;
        if(r < 9) lun[j++] = tmp_lun + 1;
        i++;
    }
    printf("%lld\n", lun[K-1]);

    return 0;
}
