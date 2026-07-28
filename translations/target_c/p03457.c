
#include <stdio.h>

int main(){
    int N, t, x, y, i, flg=0;

    scanf("%d", &N);

    for(i=0; i<N; i++){
        scanf("%d %d %d", &t, &x, &y);
        if((t < x+y) || (t % 2 != (x+y) % 2))
            flg = 1;
    }

    if(flg == 0)
        printf("Yes\n");
    else
        printf("No\n");

    return 0;
}